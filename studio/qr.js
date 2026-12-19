/* A tiny QR encoder for the phone pairing link: byte mode, error correction M, versions 1-6 (up to 106 bytes,
   plenty for a URL). No dependencies. qrSvg(text) -> an <svg> string, or "" if the text is too long. */
(function(){
// [data bytes per block, EC bytes per block, blocks] for level M
const V=[null,[16,10,1],[28,16,1],[44,26,1],[32,18,2],[43,24,2],[27,16,4]];
const EXP=new Array(512), LOG=new Array(256);
for(let i=0,x=1;i<255;i++){ EXP[i]=x; LOG[x]=i; x<<=1; if(x&256) x^=0x11d; }
for(let i=255;i<512;i++) EXP[i]=EXP[i-255];
const mul=(a,b)=>a&&b?EXP[LOG[a]+LOG[b]]:0;

function codewords(data, v){
  const [dpb,ecb,nb]=V[v], cap=dpb*nb, bits=[];
  const put=(val,n)=>{ for(let i=n-1;i>=0;i--) bits.push((val>>>i)&1); };
  put(4,4); put(data.length,8); data.forEach(b=>put(b,8));
  put(0,Math.min(4,cap*8-bits.length)); while(bits.length%8) bits.push(0);
  const bytes=[]; for(let i=0;i<bits.length;i+=8){ let b=0; for(let j=0;j<8;j++) b=b<<1|bits[i+j]; bytes.push(b); }
  for(let p=0;bytes.length<cap;p^=1) bytes.push(p?0x11:0xEC);
  let gen=[1];                                         // generator polynomial, highest power first
  for(let i=0;i<ecb;i++){ const g=new Array(gen.length+1).fill(0); gen.forEach((c,j)=>{ g[j]^=c; g[j+1]^=mul(c,EXP[i]); }); gen=g; }
  const ds=[], es=[];
  for(let b=0;b<nb;b++){
    const d=bytes.slice(b*dpb,(b+1)*dpb), r=new Array(ecb).fill(0);
    d.forEach(x=>{ const f=x^r.shift(); r.push(0); for(let j=0;j<ecb;j++) r[j]^=mul(gen[j+1],f); });
    ds.push(d); es.push(r);
  }
  const out=[]; for(let i=0;i<dpb;i++) ds.forEach(d=>out.push(d[i])); for(let i=0;i<ecb;i++) es.forEach(r=>out.push(r[i]));
  return out;
}

const MASKS=[(r,c)=>(r+c)%2===0,(r)=>r%2===0,(r,c)=>c%3===0,(r,c)=>(r+c)%3===0,(r,c)=>(Math.floor(r/2)+Math.floor(c/3))%2===0,
  (r,c)=>r*c%2+r*c%3===0,(r,c)=>(r*c%2+r*c%3)%2===0,(r,c)=>((r+c)%2+r*c%3)%2===0];

function build(v, cw, mask){
  const n=17+4*v, M=[...Array(n)].map(()=>new Array(n).fill(null));
  const set=(r,c,x)=>{ if(r>=0&&c>=0&&r<n&&c<n) M[r][c]=x; };
  for(const [r0,c0] of [[0,0],[0,n-7],[n-7,0]])
    for(let i=-1;i<=7;i++) for(let j=-1;j<=7;j++){
      const inside=i>=0&&i<=6&&j>=0&&j<=6;
      set(r0+i,c0+j, inside&&(i===0||i===6||j===0||j===6||(i>=2&&i<=4&&j>=2&&j<=4)));
    }
  for(let i=8;i<n-8;i++){ M[6][i]=i%2===0; M[i][6]=i%2===0; }
  if(v>=2){ const a=n-7; for(let i=-2;i<=2;i++) for(let j=-2;j<=2;j++) M[a+i][a+j]=Math.max(Math.abs(i),Math.abs(j))!==1; }
  // format information (level M = 00), BCH(15,5) with the standard XOR mask
  const data=mask; let rem=data; for(let i=0;i<10;i++) rem=(rem<<1)^((rem>>>9)*0x537);
  const f=((data<<10)|rem)^0x5412, bit=i=>((f>>>i)&1)===1;
  for(let i=0;i<=5;i++) M[i][8]=bit(i);
  M[7][8]=bit(6); M[8][8]=bit(7); M[8][7]=bit(8);
  for(let i=9;i<15;i++) M[8][14-i]=bit(i);
  for(let i=0;i<8;i++) M[8][n-1-i]=bit(i);
  for(let i=8;i<15;i++) M[n-15+i][8]=bit(i);
  M[n-8][8]=true;                                      // the dark module
  const fn=M.map(row=>row.map(x=>x!==null));
  let k=0, up=true; const total=cw.length*8;
  for(let right=n-1;right>=1;right-=2){
    if(right===6) right=5;
    for(let t=0;t<n;t++){ const r=up?n-1-t:t;
      for(const c of [right,right-1]){ if(fn[r][c]) continue;
        let b=false; if(k<total){ b=((cw[k>>3]>>>(7-(k&7)))&1)===1; k++; }
        M[r][c]=b!==MASKS[mask](r,c); } }
    up=!up;
  }
  return M;
}

function penalty(M){                                   // rules 1, 2 and 4 of the spec (enough to avoid ugly masks)
  const n=M.length; let p=0, dark=0;
  for(let a=0;a<n;a++) for(const line of [M[a], M.map(r=>r[a])]){
    let run=1; for(let i=1;i<=n;i++){ if(i<n&&line[i]===line[i-1]) run++; else { if(run>=5) p+=run-2; run=1; } } }
  for(let r=0;r<n;r++) for(let c=0;c<n;c++){ if(M[r][c]) dark++;
    if(r<n-1&&c<n-1&&M[r][c]===M[r+1][c]&&M[r][c]===M[r][c+1]&&M[r][c]===M[r+1][c+1]) p+=3; }
  return p+10*Math.max(0,Math.ceil(Math.abs(dark*20-n*n*10)/(n*n))-1);
}

function qrMatrix(text){
  const data=[...new TextEncoder().encode(text)];
  let v=1; while(v<=6 && V[v][0]*V[v][2]<data.length+2) v++;
  if(v>6) return null;
  const cw=codewords(data,v); let best=null, bp=Infinity;
  for(let m=0;m<8;m++){ const M=build(v,cw,m), p=penalty(M); if(p<bp){ bp=p; best=M; } }
  return best;
}

function qrSvg(text){
  const M=qrMatrix(text); if(!M) return "";
  const n=M.length, q=4; let d="";
  M.forEach((row,r)=>row.forEach((x,c)=>{ if(x) d+=`M${c+q} ${r+q}h1v1h-1z`; }));
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${n+2*q} ${n+2*q}" shape-rendering="crispEdges"><rect width="100%" height="100%" fill="#fff"/><path d="${d}" fill="#000"/></svg>`;
}
const g=typeof window!=="undefined"?window:globalThis; g.qrSvg=qrSvg; g.qrMatrix=qrMatrix;
})();
