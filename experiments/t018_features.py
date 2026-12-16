"""Cache T018 fingerprints and packed atom/bond arrays for shared workers."""
import json
from multiprocessing import Pool
import os
from pathlib import Path

import numpy as np
import pandas as pd
from rdkit import Chem, RDLogger
from rdkit.Chem import rdFingerprintGenerator
from scipy import sparse
from chemprop.featurizers import SimpleMoleculeMolGraphFeaturizer

from t018_prepare import R, sha, json_save


GEN = rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=2048,includeChirality=True)
GRAPH = SimpleMoleculeMolGraphFeaturizer()
STEP = 4096


def build_one(smiles):
    mol=Chem.MolFromSmiles(smiles)
    graph=GRAPH(mol)
    return (np.packbits(GEN.GetFingerprintAsNumPy(mol)),graph.V.astype("float32"),
            graph.E.astype("float32"),graph.edge_index.astype("int32"),graph.rev_edge_index.astype("int32"))


def write_shard(job):
    i,smiles=job
    path=R/"shards"/f"{i:06d}.npz"
    if path.exists():
        return str(path)
    RDLogger.DisableLog("rdApp.error")
    f,v,e,indices,rev=zip(*(build_one(m) for m in smiles))
    tmp=path.with_suffix(".part")
    with tmp.open("wb") as handle:
        np.savez(handle,fp=np.stack(f),V=np.concatenate(v),E=np.concatenate(e),
                 edge=np.hstack(indices),rev=np.concatenate(rev),
                 nv=np.array([len(x) for x in v],dtype=np.int32),
                 ne=np.array([len(x) for x in e],dtype=np.int32))
    tmp.replace(path)
    return str(path)


def feature_store():
    if (R/"features.json").exists():
        return
    assert (R/"data.json").exists()
    smiles=pd.read_csv(R/"structures.csv",usecols=["smiles"],keep_default_na=False).smiles.to_list()
    (R/"shards").mkdir(exist_ok=True)
    jobs=[(i,smiles[i:i+STEP]) for i in range(0,len(smiles),STEP)]
    nworkers=int(os.environ.get("T018_FEATURE_WORKERS","18"))
    with Pool(nworkers) as pool:
        for j,path in enumerate(pool.imap_unordered(write_shard,jobs),1):
            if j%10==0 or j==len(jobs):
                print("SHARDS",j,len(jobs),flush=True)
    paths=[R/"shards"/f"{i:06d}.npz" for i,_ in jobs]
    counts=[]
    for p in paths:
        with np.load(p) as z:
            counts.append((z["nv"],z["ne"]))
    nv,ne=[np.concatenate(column) for column in zip(*counts)]
    voff=np.r_[0,np.cumsum(nv)]
    eoff=np.r_[0,np.cumsum(ne)]
    assert len(nv)==len(smiles)
    names=("V","E","edge","rev","voff","eoff")
    destination=R/"graph"
    destination.mkdir(exist_ok=True)
    with np.load(paths[0]) as z:
        specs=dict(V=((int(voff[-1]),z["V"].shape[1]),"float32"),
                   E=((int(eoff[-1]),z["E"].shape[1]),"float32"),
                   edge=((2,int(eoff[-1])),"int32"),rev=((int(eoff[-1]),),"int32"))
    out={key:np.lib.format.open_memmap(destination/f"{key}.part",mode="w+",dtype=dtype,shape=shape)
         for key,(shape,dtype) in specs.items()}
    fps=[]
    for (i,_),p,(vv,ee) in zip(jobs,paths,counts):
        with np.load(p) as z:
            v=slice(voff[i],voff[i+len(vv)])
            e=slice(eoff[i],eoff[i+len(ee)])
            out["V"][v]=z["V"]
            out["E"][e]=z["E"]
            out["edge"][:,e]=z["edge"]
            out["rev"][e]=z["rev"]
            fps.append(sparse.csr_matrix(np.unpackbits(z["fp"],axis=1).astype("float32")))
    for key,value in out.items():
        value.flush()
        (destination/f"{key}.part").replace(destination/f"{key}.npy")
    np.save(destination/"voff.npy",voff)
    np.save(destination/"eoff.npy",eoff)
    sparse.save_npz(R/"morgan.tmp.npz",sparse.vstack(fps,format="csr"))
    (R/"morgan.tmp.npz").replace(R/"morgan.npz")
    json_save(R/"features.json",dict(molecules=len(smiles),num_nodes=int(voff[-1]),
             num_edges=int(eoff[-1]),fingerprint=sha(R/"morgan.npz"),
             structure_sha=sha(R/"structures.csv"),
             graph={key:sha(destination/f"{key}.npy") for key in names}))
    for p in paths:
        p.unlink()
    print("FEATURES_READY",len(smiles),int(voff[-1]),flush=True)


if __name__=="__main__":
    feature_store()
