"""A fixed one-seed diagnostic of single-source prediction utility."""
import sys
from t016_common import *


def diagnose(a):
    out = R/"single"/f"{a}.npz"
    if out.exists():
        return
    tr,q,y = data(a,17,32768)
    x = Y[np.r_[tr,q],:NS]
    mx,mq = F[tr],F[q]
    fit = []
    for j in range(NS):
        col = x[:,j:j+1]
        values = response(col,col>=0)
        zz = sparse.hstack([mx,values[:len(tr)]],format="csr")
        qq = sparse.hstack([mq,values[len(tr):]],format="csr")
        fit.append(predictor(zz,y,qq))
    npz(out,q=q,pred=np.stack(fit),support=(x[len(tr):]>=0).sum(0))
    print("SINGLE_OK",a,flush=True)


if __name__=="__main__":
    (R/"single").mkdir(exist_ok=True)
    i, workers = int(sys.argv[1]),int(sys.argv[2])
    for a in TEST[i::workers]:
        diagnose(a)
