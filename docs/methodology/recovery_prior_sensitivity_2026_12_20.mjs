// Analytical research checker; no production access-control code.
function evaluate(){
 const assert=(x,msg)=>{if(!x)throw Error(msg)};
 const close=(a,b)=>Math.abs(a-b)<1e-10;
 function problem(weights,cost,threshold){
  const n=weights.length,N=2*n,initial="U".repeat(N);
  const replace=(s,j,v)=>s.slice(0,j)+v+s.slice(j+1);
  function decision(s,e){let lo=0,hi=0;for(let j=0;j<n;j++){const v=s[e*n+j];if(v==="1")lo+=weights[j];if(v!=="0")hi+=weights[j];}return lo>=threshold?"A":hi<threshold?"D":"U";}
  const coverage=s=>Number(decision(s,0)!=="U")+Number(decision(s,1)!=="U");
  const candidates=(s,b)=>Array.from({length:N},(_,i)=>i).filter(j=>s[j]==="U"&&cost[j%n]<=b&&decision(s,Math.floor(j/n))==="U");
  function q(s,j,rho){let a=0,f=0;for(const v of s.slice(Math.floor(j/n)*n,(Math.floor(j/n)+1)*n)){a+=Number(v==="0"||v==="1");f+=Number(v==="F");}
   const I=(1-rho)*2**(-a-f),p=rho/2*Number(f===0),m=rho/2*Number(a===0);assert(I+p+m>0,"zero-mass history");return (I/2+p)/(I+p+m);
  }
  function branches(s,j,rho){const p=q(s,j,rho);return [["F",1-p],["0",p/2],["1",p/2]].filter(a=>a[1]>0).map(([v,p])=>[replace(s,j,v),p]);}
  function planner(rho){
   const cache=new Map();
   function solve(s,b){const key=s+"|"+b;if(cache.has(key))return cache.get(key);
    let best=[coverage(s),-1];
    for(const j of candidates(s,b)){const val=branches(s,j,rho).reduce((sum,[z,p])=>sum+p*solve(z,b-cost[j%n])[0],0);if(val>best[0]+1e-12)best=[val,j];}
    cache.set(key,best);return best;
   }
   return (s,b)=>solve(s,b);
  }
  function greedy(rho){return (s,b)=>{let best=-1,gain=-1,width=-1;for(const j of candidates(s,b)){const p=q(s,j,rho),c=cost[j%n],g=p*(coverage(replace(s,j,"0"))+coverage(replace(s,j,"1"))-2*coverage(s))/(2*c),w=p*weights[j%n]/c;
    if(g>gain+1e-12||(close(g,gain)&&w>width+1e-12)){best=j;gain=g;width=w;}}return best;};}
  function expectation(policy,b,rho){const memo=new Map();function go(s,b){const key=s+"|"+b;if(memo.has(key))return memo.get(key);const j=policy(s,b);let v;if(j===-1)v=[coverage(s),0,Number(decision(s,0)==="A")+Number(decision(s,1)==="A")];else{assert(candidates(s,b).includes(j),"illegal action");v=[0,cost[j%n],0];for(const [z,p] of branches(s,j,rho)){const a=go(z,b-cost[j%n]);for(let k=0;k<3;k++)v[k]+=p*a[k];}}memo.set(key,v);return v;}return go(initial,b);}
  function worlds(policy,b,rho){let result=[0,0,0],mass=0;const bits=(i,k)=>(i>>k)&1;function pr(r){return (1-rho)/2**n+(r.every(v=>v===r[0])?rho/2:0);}
   for(let x=0;x<2**N;x++)for(let r=0;r<2**N;r++){const rec=Array.from({length:N},(_,j)=>bits(r,j)),p=pr(rec.slice(0,n))*pr(rec.slice(n))/2**N;if(!p)continue;mass+=p;let s=initial,left=b;
    while(true){const j=policy(s,left);if(j===-1)break;assert(candidates(s,left).includes(j),"world illegal action");s=replace(s,j,rec[j]?String(bits(x,j)):"F");left-=cost[j%n];}
    for(let e=0;e<2;e++){const d=decision(s,e);if(d!=="U"){let total=0;for(let j=0;j<n;j++)total+=weights[j]*bits(x,e*n+j);assert(d===(total>=threshold?"A":"D"),"resolved decision disagrees with full data");}}
    result[0]+=p*coverage(s);result[1]+=p*(b-left);result[2]+=p*(Number(decision(s,0)==="A")+Number(decision(s,1)==="A"));
   }assert(close(mass,1),"mass");return result;}
  return {initial,planner,greedy,expectation,worlds};
 }
 const old=problem([1,1],[1,1],2);
 for(const rho of [0,.25,.5,.75,1]){const plan=old.planner(rho);const expected=9/16+rho/8;assert(close(plan(old.initial,2)[0],expected),"Dec 19 reproduction");assert(close(old.worlds((s,b)=>plan(s,b)[1],2,rho)[0],expected),"Dec 19 enumeration");}
 const p=problem([1,1,2],[1,2,3],3),rows=[];
 for(const rho of [0,.5,1])for(const budget of [3,5,7]){
  const known=p.planner(rho),ind=p.planner(0),partial=p.planner(.75);
  const policies={"oracle":(s,b)=>known(s,b)[1],"greedy-known":p.greedy(rho),"greedy-independent":p.greedy(0),"planner-independent":(s,b)=>ind(s,b)[1],"planner-prior-.75":(s,b)=>partial(s,b)[1]};
  const upper=known(p.initial,budget)[0];
  for(const [name,policy] of Object.entries(policies)){const a=p.expectation(policy,budget,rho),b=p.worlds(policy,budget,rho);
   assert(a.every((v,i)=>close(v,b[i])),"recurrence vs enumeration");assert(a[0]<=upper+1e-10,"oracle bound");assert(a[1]<=budget+1e-10,"cost cap");assert(a[2]<=a[0]+1e-10,"ALLOW count");rows.push({rho,budget,policy:name,resolved:a[0]/2,spend:a[1],allow:a[2]/2,deny:(a[0]-a[2])/2,regret:(upper-a[0])/2});
  }
 }
 return rows;
}
const rows=evaluate();
console.log(Object.keys(rows[0]).join(','));
for(const row of rows) console.log(Object.values(row).join(','));
