"""Fold-safe context, activity, signed BRICS, and SSM-to-BRICS features."""
from collections import Counter
import functools
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import numpy as np
import pandas as pd
from rdkit import Chem, RDLogger
from rdkit.Chem import BRICS
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer

from t019_prepare import R, T018, digest, randint, write_npz
from t019_census import save

T015 = Path(os.environ["T015"])
PIN = {
    "pcba_assay_ssm_optimised.py": "918c22c9c78b0a34e90aae48de66da631cb4d590bd029e21969aca88c857511a",
    "pcba_assay_ssm.py": "4dbbf9f39051644aa7154271bb80335d1aeb856166611f68ae7c0ae0603216e9",
    "pcba_exact_disc2.py": "e36bfdaa89eff4659a1d94e3567e256e0dce09f227a8db9a62089e2bf6f8dedc",
}
FEATURE = ("text", "protocol", "context", "chemotype", "activity", "phi", "shared",
           "ot", "gradient", "brics_signed", "brics_conflict", "ssm_signed",
           "ssm_conflict", "matched_signed", "matched_conflict")
RDLogger.DisableLog("rdApp.warning")


@functools.lru_cache(maxsize=11000)
def brics(smiles):
    mol = Chem.MolFromSmiles(smiles)
    pieces = Chem.GetMolFrags(BRICS.BreakBRICSBonds(mol), asMols=True)
    return tuple(sorted({Chem.MolToSmiles(x, isomericSmiles=False) for x in pieces}))


def fragment_core(name):
    # Strip BRICS attachment vertices for SMARTS comparisons; keep labels in vocab IDs.
    raw = Chem.MolFromSmiles(name)
    return Chem.DeleteSubstructs(raw, Chem.MolFromSmarts("[#0]"))


def matrix(smiles, vocabulary):
    rows, cols = [], []
    for i, value in enumerate(smiles):
        for tag in brics(value):
            if tag in vocabulary:
                rows.append(i)
                cols.append(vocabulary[tag])
    return sparse.csr_matrix((np.ones(len(cols), dtype=np.float32), (rows,cols)),
                             shape=(len(smiles), len(vocabulary)))


def profile(x, y):
    positive, negative = int(y.sum()), int(len(y)-y.sum())
    present = np.asarray(x.sum(axis=0)).ravel()
    if min(positive, negative) == 0:
        return np.zeros(x.shape[1]), present
    pa = np.asarray(x.T @ y).ravel()
    na = present - pa
    cells = np.stack((pa, na, positive-pa, negative-na)) + .5
    log_or = np.log(cells[0]*cells[3]/(cells[1]*cells[2]))
    reliability = 1./(1.+np.sum(1./cells,axis=0))
    return log_or*reliability*(present > 0), present


def motifs(matrix_ssm, vocabulary, mols, labels, disc):
    if min(labels.sum(), len(labels)-labels.sum()) == 0:
        return []
    candidates, _, _ = disc.select_candidates(matrix_ssm, vocabulary, max(2., .02*len(labels)))
    p, n = labels.sum(), len(labels)-labels.sum()
    matrix_ssm = (matrix_ssm > 0).tocsc()
    possible = [[], []]
    for c in candidates:
        if c.atom_count < 3:
            continue
        i = matrix_ssm.indices[matrix_ssm.indptr[c.column]:matrix_ssm.indptr[c.column+1]]
        positives, negatives = int(labels[i].sum()), int(len(i)-labels[i].sum())
        direction = int(positives/p > negatives/n)
        score = disc.significance(positives, negatives, p, n)
        possible[direction].append((score, c.atom_count, c.smarts))
    result = []
    for direction in (0, 1):
        verified = []
        for _, length, name in sorted(possible[direction], reverse=True)[:24]:
            pattern = Chem.MolFromSmarts(name)
            present = np.fromiter((m.HasSubstructMatch(pattern) for m in mols), dtype=bool)
            a, b = labels[present].sum(), present.sum()-labels[present].sum()
            if present.sum() >= max(3, .02*len(labels)) and int(a/p > b/n) == direction:
                verified.append((disc.significance(a,b,p,n), length, name))
        for score, _, name in sorted(verified, reverse=True)[:6]:
            result.append(dict(score=float(score), direction=2*direction-1, smarts=name))
    return result


def masked_profiles(smi, m, y_real, y_shuf, keys, cores, disc, opt, seed):
    args = SimpleNamespace(walk_length=10, walkers=1, alpha=.9, walk_seed=seed,
                           walk_mode="random", progress_every=1000000)
    mols = [Chem.MolFromSmiles(x) for x in smi]
    graph = opt.GraphCache("atom")
    present_cols = np.flatnonzero(np.asarray(m.sum(axis=0)).ravel() > 0)
    values = []
    for labels in (y_real, y_shuf):
        items = [opt.original.Molecule(i, str(i), x, int(y), mol)
                 for i, (x, y, mol) in enumerate(zip(smi, labels, mols))]
        _, _, counts, totals, _ = opt.mine(items, 0, [], args, graph, training=True)
        z, vocab, _, _, _ = opt.mine(items, 1, [(counts, totals)], args, graph, training=True)
        weights, frequency = profile(m, labels)
        selected = np.zeros_like(weights)
        exact, mapping, recorded = 0, 0, []
        for item in motifs(z, vocab, mols, labels, disc):
            q = Chem.MolFromSmarts(item["smarts"])
            qn = q.GetNumAtoms()
            equality_count, mapped_count = 0, 0
            for j in present_cols:
                core = cores[j]
                atoms = core.GetNumAtoms()
                if qn <= atoms <= 2*qn and core.HasSubstructMatch(q):
                    if int(np.sign(weights[j])) != item["direction"]:
                        continue
                    selected[j] = weights[j]
                    equality_count += int(qn == atoms and q.GetNumBonds() == core.GetNumBonds())
                    mapped_count += 1
            exact += equality_count
            mapping += mapped_count
            recorded.append({**item, "mapped":mapped_count, "equal_atom_bond":equality_count})
        # One-to-one nearest log document-frequency control; unselected features only.
        # No significance ranking is used for the matches.
        local_rng = np.random.default_rng(randint(("brics-frequency", seed, len(smi))))
        tie = local_rng.permutation(len(keys))
        chosen = np.flatnonzero(selected)
        available = set(present_cols) - set(chosen)
        matched = np.zeros_like(weights)
        control = []
        for i in sorted(chosen, key=lambda k: (frequency[k], k)):
            if not available:
                break
            idx = min(available, key=lambda j: (
                abs(np.log1p(frequency[j])-np.log1p(frequency[i])), tie[j]))
            matched[idx] = weights[idx]
            control.append([int(i), int(idx), int(frequency[i]), int(frequency[idx])])
            available.remove(idx)
        values.append((weights, selected, matched,
                       dict(motifs=recorded, mapped=int(mapping), exact=int(exact),
                            distinct=int(len(chosen)), control=control, mining_vocab=len(vocab))))
    return values


def cosine(a, b):
    denom = np.linalg.norm(a)*np.linalg.norm(b)
    return float(a@b/denom) if denom else 0.


def tanimoto(x, y):
    xy = x @ y.T
    return xy / np.maximum(1, x.sum(axis=1)[:,None]+y.sum(axis=1)[None,:]-xy)


def sinkhorn(cost, epsilon=.10):
    # Balanced uniform entropy-regularized OT on structure+binary label.
    k = np.exp(-cost / epsilon)
    v = np.ones(cost.shape[1])
    for _ in range(24):
        u = 1./(len(cost)*np.maximum(k@v, 1e-30))
        v = 1./(cost.shape[1]*np.maximum(k.T@u, 1e-30))
    return float(np.sum((u[:,None]*k*v)*cost))


def binding_direction(name):
    word = name.lower()
    if any(x in word for x in ("activator","agonist","inducer", "enhancer")):
        return 1
    if any(x in word for x in ("inhibitor", "antagonist")):
        return -1
    return 0


def metadata(aids):
    raw = {}
    for p in sorted(T015.glob("pubchem*.json")):
        for row in json.loads(p.read_text())["AssaySummaries"]["AssaySummary"]:
            raw[row["AID"]] = row
    old = json.loads((T018/"design.json").read_text())
    with np.load(T018/"text.npz") as data:
        text = dict(zip(old["aids"], data["embedding"]))
    names = {a: raw[a].get("Name", "") for a in raw}
    protocols = {a: (" ".join(raw[a].get("Protocol", []) or raw[a].get("Description", []))
                     or names[a]) for a in raw}
    tf = TfidfVectorizer(ngram_range=(1,2), sublinear_tf=True, max_features=4096)
    tf.fit([protocols[int(a)] for a in aids])
    protocol = dict(zip(raw, tf.transform([protocols[a] for a in raw]).toarray()))
    tids = {a: frozenset((v.get("ProteinAccession", v.get("Name",""))) for v in row.get("Target", [])
                         if v.get("ProteinAccession") or v.get("Name")) for a,row in raw.items()}
    return raw, names, text, protocol, tids


def context(a, b, meta):
    raw, names, text, protocol, tids = meta
    same_direction = binding_direction(names[a]) == binding_direction(names[b])
    role = float(same_direction and binding_direction(names[a]) != 0)
    shared = float(bool(tids[a] & tids[b]))
    # Deposit identity is reported separately and cannot dominate disjoint campaigns.
    same_method = float(bool(raw[a].get("Method")) and raw[a].get("Method") == raw[b].get("Method"))
    return (cosine(text[a], text[b]), cosine(protocol[a], protocol[b]),
            (role + shared + same_method) / 3.)


def signed(t, x):
    w = np.abs(t)
    agree = ((np.sign(x) == np.sign(t)) & (x != 0))*np.minimum(1., np.abs(x))
    oppose = ((np.sign(x) == -np.sign(t)) & (x != 0))*np.minimum(1., np.abs(x))
    return w@agree/max(w.sum(), 1e-12), w@oppose/max(w.sum(), 1e-12), agree


def pairwise(ids, labels, qx, qt, fpx, fpt, xt, xs, b, a, meta):
    similarity = tanimoto(fpt, fpx)
    chemistry = float(similarity.max(axis=1).mean())
    distribution = []
    for c in (0, 1):
        r, s = qt == c, labels == c
        if r.any() and s.any():
            distribution.append(float(similarity[np.ix_(r,s)].max(axis=1).mean()))
    activity = float(np.mean(distribution)) if distribution else 0.
    rows = {int(i): int(v) for i, v in zip(ids, labels)}
    common = [(int(v), rows[int(i)]) for i,v in zip(qx, qt) if int(i) in rows]
    phi, observed = 0., len(common)
    if observed >= 4:
        u, v = np.array(common).T
        if u.max() > u.min() and v.max() > v.min():
            phi = float(np.corrcoef(u,v)[0,1])*observed/(8+observed)
    # Gradient of the balanced logistic probe at one shared fixed initialization.
    def gradient(f, y):
        if y.max() == y.min():
            return np.zeros(f.shape[1])
        return f[y == 1].mean(0)-f[y == 0].mean(0)
    grad = cosine(gradient(fpt,qt), gradient(fpx,labels))
    ot = -sinkhorn(1.-similarity + .35*(qt[:,None] != labels[None,:]))
    stats, covers = [], []
    for vec in xs:
        match, oppose, coverage = signed(xt, vec)
        stats.extend((match, oppose))
        covers.append(coverage)
    values = [*context(a,b,meta), chemistry, activity, phi, min(observed/8, 1.), ot, grad,
              *stats]
    assert len(values) == len(FEATURE)
    return values, covers


def run(scope, seed):
    base = R / "pcba" / scope
    dest = base / "features" / f"ssm-audit-{seed}.json"
    if dest.exists():
        return
    for name, sha in PIN.items():
        assert digest(T015/"ssm_ref"/name) == sha
    sys.path.insert(0, str(T015/"ssm_ref"))
    import pcba_assay_ssm_optimised as opt
    import pcba_exact_disc2 as disc

    start = time.monotonic()
    manifest = json.loads((R/"pcba_design.json").read_text())
    df = pd.read_csv(T018/"structures.csv", usecols=["smiles"], keep_default_na=False)
    smiles = df.smiles.to_numpy()
    fp = sparse.load_npz(T018/"morgan.npz").tocsr()
    with np.load(base/"inputs"/f"pool-{seed}.npz") as pool:
        aids, obs, y = (pool[k] for k in ("aids","obs","y"))
    meta = metadata(aids)
    occurrences = Counter(fragment for i in np.unique(obs) for fragment in brics(smiles[i]))
    keys = sorted(k for k,n in occurrences.items() if n >= 2)
    vocab = {k:i for i,k in enumerate(keys)}
    cores = [fragment_core(k) for k in keys]
    matrices, stats = [], []
    shuffled = []
    for a,x,v in zip(aids,obs,y):
        perm = np.random.default_rng(randint(("selector-label", scope, int(a), seed)))
        yy = perm.permutation(v)
        shuffled.append(yy)
        xsmiles = smiles[x]
        m = matrix(xsmiles,vocab)
        pair = masked_profiles(xsmiles,m,v,yy,keys,cores,disc,opt,seed)
        matrices.append(pair)
        stats.append(dict(aid=int(a), class_count=int(v.sum()),
                          original=pair[0][3], shuffled=pair[1][3]))
        print("SSM", scope, seed, int(a), pair[0][3]["distinct"], flush=True)
    raw_fp = [fp[i].toarray().astype(np.float32) for i in obs]
    src_sim = np.zeros((len(aids),len(aids),3))
    for i,j in zip(*np.triu_indices(len(aids),1)):
        a,b = int(aids[i]),int(aids[j])
        dx = tanimoto(raw_fp[i][::2], raw_fp[j][::2])
        stats_ij = (cosine(meta[2][a],meta[2][b]), (dx.max(0).mean()+dx.max(1).mean())/2,
                    cosine(matrices[i][0][0],matrices[j][0][0]))
        src_sim[i,j] = src_sim[j,i] = stats_ij
    roles = manifest["roles"]
    for name in ("meta","develop","fresh","historical"):
        for a in roles[name]:
            with np.load(base/"inputs"/f"fold-{a}-{seed}.npz") as pack:
                xt, yt = (pack[k] for k in ("support","y"))
            mt = matrix(smiles[xt],vocab)
            fpt = fp[xt].toarray().astype(np.float32)
            rng = np.random.default_rng(randint(("target-selector", scope, a, seed)))
            for variant, ty in (("real",yt), ("shuf",rng.permutation(yt))):
                tpro = profile(mt, ty)[0]
                v = int(variant == "shuf")
                rows, group = [], []
                for i, b in enumerate(aids):
                    xpro = matrices[i][v][:3]
                    vec, cover = pairwise(obs[i], (shuffled if v else y)[i], xt, ty, raw_fp[i], fpt,
                                          tpro, xpro, int(b), int(a), meta)
                    rows.append(vec)
                    group.append(cover)
                write_npz(base/"features"/f"{a}-{seed}-{variant}.npz",
                          aids=aids, features=np.array(rows), redundancy=src_sim,
                          coverage=np.array(group), target_weights=np.abs(tpro), support_pos=yt.sum())
    save(dest, dict(scope=scope, seed=seed, seconds=time.monotonic()-start,
                    ssm=stats, fragment_vocabulary=keys, ssm_sha256=PIN))


if __name__ == "__main__":
    run(sys.argv[1],int(sys.argv[2]))
