"""Offline characterization of pinned pilot code, without importing pilot modules."""
import argparse
import ast
import functools
import hashlib
import importlib.metadata
import json
import pathlib
import platform
import subprocess
import tempfile
import warnings

import numpy as np
from scipy import sparse
from scipy.stats import rankdata
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from rdkit import Chem
from rdkit.Chem import BRICS, rdFingerprintGenerator
from rdkit.Chem.MolStandardize import rdMolStandardize as std
from rdkit.Chem.Scaffolds.MurckoScaffold import MurckoScaffoldSmiles
import torch


PIN = "637761e42b141dfe8344008dcf192e5b15ab76a6"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-repo", type=pathlib.Path, required=True)
    parser.add_argument("--output-dir", type=pathlib.Path, required=True)
    args = parser.parse_args()
    source_root = args.source_repo.resolve()
    output_root = args.output_dir.resolve()
    if source_root == output_root or source_root in output_root.parents:
        parser.error("Keep review output outside the source checkout")

    def git(*parts):
        return subprocess.check_output(["git", "-C", str(args.source_repo), *parts])

    assert git("rev-parse", PIN).decode().strip() == PIN
    names = [p for p in git("ls-tree", "-r", "--name-only", PIN, "experiments").decode().splitlines()
             if p.endswith((".py", ".sh", ".js"))]
    sources = {name: git("show", PIN + ":" + name) for name in names}
    inventory = []
    for name, content in sources.items():
        tree = ast.parse(content.decode("utf-8-sig")) if name.endswith(".py") else None
        inventory.append(dict(path=name, sha256=hashlib.sha256(content).hexdigest(),
                              lines=len(content.splitlines()),
                              functions=[dict(name=n.name, line=n.lineno, end=n.end_lineno)
                                         for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
                              if tree else []))

    def extract(name, functions, scope, optimize=0):
        tree = ast.parse(sources["experiments/" + name].decode("utf-8-sig"))
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in functions]
        assert {n.name for n in nodes} == set(functions)
        exec(compile(ast.Module(nodes, []), name, "exec", optimize=optimize), scope)
        return scope

    results = []

    def record(name, observation, category):
        results.append(dict(name=name, observation=observation, category=category))

    common = extract("edge_common.py", ["rank", "association", "ranking", "features", "sha", "fingerprint"],
                     dict(np=np, rankdata=rankdata, hashlib=hashlib, pathlib=pathlib))
    obs = np.tile(np.array([[0, 1], [1, 0], [0, 1], [1, 0]]), (1, 7)).astype(np.int8)
    labels = np.array([0., 1., 0., 1.])
    score = common["association"](obs, labels)
    np.testing.assert_allclose(score, common["association"](obs, 1 - labels))
    assert np.all(common["association"](np.full_like(obs, -1), labels) == 0)
    record("association", "Absolute association is invariant to label inversion; all-missing source scores zero.", "reuse")
    common.update(Y=np.column_stack([obs, labels]), E=np.eye(15), T=np.eye(15), aids=list(range(15)),
                  fold=lambda a, s, k: (np.array([0, 1]), np.array([2, 3]), labels[:2]))
    unknown = common["ranking"](14, 17, 2, "typo_selector", .75)
    assert np.array_equal(unknown, common["ranking"](14, 17, 2, "fusion", .75))
    record("unknown_selector", "Unknown selector silently returns the fusion ranking.", "adapt")
    common["Y"][:, 6:14] = -1
    x, _, counts = common["features"](14, 17, 2, "fusion", .75)
    assert np.all(x[:, 14:].sum(1) == 4) and np.all(x[:, :14] <= x[:, 14:]) and counts.sum() == 16
    record("response_mask", "Four available source values selected; positivity and availability are separate.", "reuse")
    common["Y"][:, 3:14] = -1
    try:
        common["features"](14, 17, 2, "fusion", .75)
    except AssertionError:
        record("sparse_query", "A row with three observed sources aborts under the fixed four-source policy.", "adapt")
    else:
        raise AssertionError("Expected the registered four-source precondition to reject this row")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        assert not np.isfinite(common["rank"](np.array([3.]))).all()
    record("singleton_rank", "One candidate produces a nonfinite rank because the denominator is n-1.", "adapt")

    chem = dict(np=np, Chem=Chem, std=std, lru_cache=functools.lru_cache, BRICS=BRICS,
                gen=rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048, includeChirality=True),
                MurckoScaffoldSmiles=MurckoScaffoldSmiles)
    extract("prepare.py", ["clean"], chem)
    extract("edge_panel.py", ["make"], chem)
    assert chem["clean"]("CCO") == "CCO" and chem["make"]("CCO") is None
    assert chem["clean"]("CCCC[NH3+].[Cl-]") == chem["make"]("CCCC[NH3+].[Cl-]")[0]
    assert chem["make"]("CCCC")[2] == []
    record("chemistry_policy", "T014 accepts ethanol; T015 excludes it. Both agree on a five-heavy-atom salt. Uncut butane has no BRICS terms.", "adapt")

    lr_scope = extract("edge_select.py", ["profile"], dict(LogisticRegression=LogisticRegression))
    try:
        lr_scope["profile"](np.eye(4), np.zeros(2))
    except ValueError:
        record("single_class_lr", "T015 response LR rejects a one-class training set.", "adapt")
    else:
        raise AssertionError("Expected sklearn to reject the one-class fixture")
    legacy = extract("design.py", ["predict"], dict(np=np, matrix=lambda ids: sparse.eye(len(ids)), labels=lambda ids: np.zeros(len(ids))))
    pred, _ = legacy["predict"]([0, 1], [2, 3])
    assert np.array_equal(pred, [0, 0])
    record("single_class_t014", "T014 has an explicit constant fallback, unlike the T015 LR helper.", "reuse")

    embedding = extract("edge_embedding.py", ["unit"], dict(np=np))
    descriptor = extract("edge_policy.py", ["descriptor"],
                         dict(np=np, unit=embedding["unit"], association=common["association"], rank=common["rank"],
                              E=np.eye(15), T=np.eye(15)))
    source_obs = obs.copy()
    source_obs[:, 0] = -1
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        vector = descriptor["descriptor"](labels, source_obs, sparse.eye(4, format="csr"), 14, np.arange(14))
    assert not np.isfinite(vector).all()
    record("unobserved_source_embedding", "An entirely unobserved source column creates nonfinite descriptor coordinates.", "adapt")

    class CpuTorch:
        def __getattr__(self, name):
            return getattr(torch, name)

        def as_tensor(self, *positional, **keywords):
            keywords["device"] = "cpu"
            return torch.as_tensor(*positional, **keywords)

    neighbors = extract("edge_controls.py", ["neighbours"], dict(np=np, torch=CpuTorch()))["neighbours"]
    no_evidence = neighbors(np.zeros((129, 8), dtype=np.float32), np.tile([0., 1.], 64))
    np.testing.assert_allclose(no_evidence[:3], .5)
    assert np.all(no_evidence[3] == 0)
    record("zero_similarity", "Zero similarity returns training prevalence (0.5), with max similarity zero; no abstention status.", "adapt")
    try:
        neighbors(np.ones((4, 8), dtype=np.float32), labels[:3])
    except RuntimeError:
        record("small_neighbor_pool", "Fewer than 128 anchors fails at fixed topk(128). CPU allocation shim only; ranking body unchanged.", "adapt")
    else:
        raise AssertionError("Expected topk to reject three training anchors")

    metrics = extract("edge_score.py", ["metrics"], dict(np=np, average_precision_score=average_precision_score,
                                                        roc_auc_score=roc_auc_score))["metrics"]
    assert metrics(np.array([1, 0]), np.array([1., 0]), np.array([2, 1]))[0] == 1
    assert np.isnan(metrics(np.array([0, 0]), np.array([1., 0]), np.array([2, 1]))[0])
    record("metrics", "Perfect ranking AP is one; single-class query AP is undefined.", "reuse")

    with tempfile.TemporaryDirectory() as folder:
        root = pathlib.Path(folder)
        (root / "split.json").write_text('{"fixed":true}')
        module = root / "edge_common.py"
        module.write_bytes(sources["experiments/edge_common.py"])
        common.update(R=root, __file__=str(module))
        np.save(root / "morgan.npy", np.zeros((2, 2)))
        before = common["fingerprint"](14, 17, 2, "fusion", "lr", .75)
        before_data = common["sha"](root / "morgan.npy")
        np.save(root / "morgan.npy", np.ones((2, 2)))
        after = common["fingerprint"](14, 17, 2, "fusion", "lr", .75)
        assert before_data != common["sha"](root / "morgan.npy") and before == after
    record("cache_identity", "Changing Morgan cache bytes leaves the prediction fingerprint unchanged.", "adapt")

    archive_tree = ast.parse(sources["experiments/edge_archive.py"].decode("utf-8-sig"))
    loop = next(n for n in ast.walk(archive_tree) if isinstance(n, ast.For)
                and isinstance(n.target, ast.Name) and n.target.id == "p")
    selected = []

    class FakeZip:
        def write(self, source, destination):
            selected.append(destination)

    root = pathlib.Path("/fixture")
    archive_scope = dict(R=root, paths=[root / "directed_reference.py", root / "visible.npy"], out=FakeZip())
    exec(compile(ast.Module([loop], []), "edge_archive.py", "exec"), archive_scope)
    assert "metadata/directed_reference.py" in selected and all("visible.npy" not in x for x in selected)
    record("archive_selection", "The actual ZIP selection loop includes directed_reference.py while excluding the matrix.", "adapt")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    report = dict(source_commit=PIN, python=platform.python_version(), files=len(inventory), probes=len(results),
                  dependencies={name: importlib.metadata.version(name) for name in
                                ["numpy", "scipy", "scikit-learn", "rdkit", "torch"]},
                  method="AST-extracted original function bodies and bounded synthetic inputs; no pilot imports, no labels or training",
                  results=results)
    for name, value in [("source_inventory.json", dict(source_commit=PIN, files=inventory)), ("probe_results.json", report)]:
        (args.output_dir / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
