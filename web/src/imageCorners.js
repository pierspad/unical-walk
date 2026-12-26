// Minimum eigenvalue of the gradient covariance in a 5x5 neighbourhood.
// A straight edge has only one strong direction. Prefer a nearby junction.
export function nearestCorner(gray, size, radius) {
  const mid = (size-1)/2;
  let best = 400, offset = null;
  for (let y=-radius;y<=radius;y++) for (let x=-radius;x<=radius;x++) {
    const d2=x*x+y*y;
    if (d2>radius*radius) continue;
    let xx=0, xy=0, yy=0;
    for (let v=-2;v<=2;v++) for (let u=-2;u<=2;u++) {
      const i=(mid+y+v)*size+mid+x+u;
      const dx=gray[i+1]-gray[i-1], dy=gray[i+size]-gray[i-size];
      xx+=dx*dx; yy+=dy*dy; xy+=dx*dy;
    }
    const score=(xx+yy-Math.hypot(xx-yy,2*xy))/50/(1+3*d2/(radius*radius));
    if (score>best) { best=score; offset=[x,y]; }
  }
  return offset;
}

export function cornerFinder(img) {
  const radius=10, size=2*radius+7, mid=(size-1)/2;
  const canvas=document.createElement("canvas");
  canvas.width=canvas.height=size;
  const ctx=canvas.getContext("2d",{willReadFrequently:true});
  const w=img.naturalWidth,h=img.naturalHeight;
  const scale=Math.min(1,1440/Math.max(w,h));
  const gray=new Uint8Array(size*size);
  return pt=>{
    const x=pt[0]*w,y=pt[1]*h;
    if (Math.min(x,y,w-x,h-y)*scale<mid+1) return pt;
    ctx.drawImage(img,x-mid/scale,y-mid/scale,size/scale,size/scale,0,0,size,size);
    const rgba=ctx.getImageData(0,0,size,size).data;
    for (let i=0;i<gray.length;i++) gray[i]=(rgba[4*i]+2*rgba[4*i+1]+rgba[4*i+2])/4;
    const delta=nearestCorner(gray,size,radius);
    if (!delta || (!delta[0] && !delta[1])) return pt;
    return [pt[0]+delta[0]/(w*scale),pt[1]+delta[1]/(h*scale)];
  };
}
