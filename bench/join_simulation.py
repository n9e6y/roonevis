"""Reference for the joining rule in .claude/skills/long-audio, with a simulation that tries to break it.

Run: python bench/join_simulation.py
Made-up words and times, not real speech. It shows the logic holds, not how accurate an engine is.
`join` is the part to port to src/roonevis/joining.py, with proper tests.
"""
import random
def align(A,B,tol=.7):
    """Pair equal words, in order, only when their times are close. Most pairs win, then smallest time difference."""
    n,m=len(A),len(B);D=[[(0,0.)]*(m+1) for _ in range(n+1)]
    def ok(i,j): return A[i][1]==B[j][1] and abs(A[i][0]-B[j][0])<=tol
    for i in range(n-1,-1,-1):
        for j in range(m-1,-1,-1):
            c=[D[i+1][j],D[i][j+1]]
            if ok(i,j): c.append((D[i+1][j+1][0]+1,D[i+1][j+1][1]-abs(A[i][0]-B[j][0])))
            D[i][j]=max(c)
    i=j=0;P=[]
    while i<n and j<m:
        if ok(i,j) and D[i][j]==(D[i+1][j+1][0]+1,D[i+1][j+1][1]-abs(A[i][0]-B[j][0])): P.append((i,j));i+=1;j+=1
        elif D[i][j]==D[i+1][j]: i+=1
        else: j+=1
    return P
def join(L,R,b,ctx=1.0,near=.35):
    """L, R: words (start, text, id) of two neighbouring pieces; b: the cut. Returns (words, seam_is_doubtful)."""
    li=[i for i,w in enumerate(L) if w[0]>b-ctx-.7]; ri=[i for i,w in enumerate(R) if w[0]<b+ctx+.7]
    P=align([L[i] for i in li],[R[i] for i in ri]); ml={li[i] for i,_ in P}; mr={ri[j] for _,j in P}
    uL=[i for i in li if i not in ml]; uR=[i for i in ri if i not in mr]
    lone=lambda t,O: all(abs(t-w[0])>near for w in O)
    kL=[i for i in range(len(L)) if i in ml or L[i][0]<b or lone(L[i][0],[R[k] for k in uR])]
    kR=[i for i in range(len(R)) if i not in mr and (R[i][0]>=b or lone(R[i][0],[L[k] for k in uL]))]
    out=[(L[i][0],0,i,L[i]) for i in kL]+[(R[i][0],1,i,R[i]) for i in kR]
    # doubtful: any word both pieces should have heard, but only one did
    un=[L[i][0] for i in uL]+[R[i][0] for i in uR]
    return [x[3] for x in sorted(out)], any(abs(t-b)<=ctx-.35 for t in un)
def run(jit,err,trials=400,seed=1):
    random.seed(seed);lost=rep=tot=seams=flag=silent=0
    for _ in range(trials):
        t=0;W=[]
        while t<120:
            d=random.uniform(.15,.6);W.append((t,t+d,random.randrange(60)));t+=d+(random.uniform(.2,1) if random.random()<.12 else .02)
        end=t;cuts=[0]
        while end-cuts[-1]>18:
            a=cuts[-1];g=[(W[i+1][0]-W[i][1],(W[i+1][0]+W[i][1])/2) for i in range(len(W)-1) if a+8<=(W[i+1][0]+W[i][1])/2<=a+18];cuts.append(max(g)[1])
        cuts.append(end);acc=None
        for a,b in zip(cuts,cuts[1:]):
            H=[(s+random.uniform(-jit,jit),x if random.random()>=err else 1000+random.randrange(10**6),i) for i,(s,e,x) in enumerate(W) if s>=a-1 and e<=b+1]
            if acc is None: acc=H;continue
            acc,f=join(acc,H,a);seams+=1;flag+=f
            ids=[w[2] for w in acc if abs(W[w[2]][0]-a)<2]; true=[i for i,w in enumerate(W) if abs(w[0]-a)<2 and w[1]<=b+1]
            bad=len(set(true)-set(ids))+len(ids)-len(set(ids)); silent+= bad>0 and not f
        c={}
        for w in acc:c[w[2]]=c.get(w[2],0)+1
        tot+=len(W);lost+=sum(i not in c for i in range(len(W)));rep+=sum(v-1 for v in c.values())
    print(f"time error ±{jit:.2f}s, {err:.0%} words misheard: {tot} words, lost {lost}, repeated {rep}, seams {seams}, marked {flag}, wrong but unmarked {silent}")
if __name__=="__main__":
    for e in (0,.1,.2):
        for j in (0,.08,.16,.3): run(j,e)
