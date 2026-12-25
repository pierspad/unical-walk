import {Box3, Line3, Vector3, Raycaster} from "three";
import {MeshBVH,acceleratedRaycast} from "three-mesh-bvh";

// The campus GLB is baked in world metres. Keep the analytic wall segments for
// intentional barriers, then test the actual triangles for unmodelled details.
export function createWalkCollision() {
  const structures=[], sight=[];
  const segment=new Line3(), bounds=new Box3(), onMesh=new Vector3(), onAxis=new Vector3();
  const ray=new Raycaster();
  ray.firstHitOnly=true;
  const normal=new Vector3();
  function add(mesh, structural) {
    mesh.geometry.boundsTree ??= new MeshBVH(mesh.geometry);
    mesh.raycast=acceleratedRaycast;
    sight.push(mesh);
    if (structural) structures.push(mesh.geometry.boundsTree);
  }
  function pushOut(pos,radius) {
    // Constrain the torso and head, leaving the bottom 36 cm for stair risers.
    segment.start.set(pos.x,pos.y+.72,pos.z);
    segment.end.set(pos.x,pos.y+1.50,pos.z);
    bounds.min.copy(segment.start).addScalar(-radius);
    bounds.max.copy(segment.end).addScalar(radius);
    let moved=false;
    const cast={
      intersectsBounds: box=>bounds.intersectsBox(box),
      intersectsTriangle: tri=>{
        if (Math.abs(tri.getNormal(normal).y)>.7) return false;
        const distance=tri.closestPointToSegment(segment,onMesh,onAxis);
        if (distance>=radius || onMesh.y<pos.y+.36 || onMesh.y>pos.y+1.81) return false;
        const x=onAxis.x-onMesh.x,z=onAxis.z-onMesh.z;
        const horizontal=Math.hypot(x,z);
        if (horizontal<1e-7) return false;
        const correction=(Math.sqrt(Math.max(0,radius**2-(onAxis.y-onMesh.y)**2))-horizontal)/horizontal;
        pos.x+=x*correction;
        pos.z+=z*correction;
        segment.start.x=segment.end.x=pos.x;
        segment.start.z=segment.end.z=pos.z;
        moved=true;
        return false;
      }
    };
    for (const tree of structures) tree.shapecast(cast);
    return moved;
  }
  function constrainCamera(origin,eye) {
    ray.ray.direction.subVectors(eye,origin);
    ray.far=ray.ray.direction.length()+.18;
    ray.ray.direction.normalize();
    ray.ray.origin.copy(origin);
    const hit=ray.intersectObjects(sight,false)[0];
    if (hit) eye.copy(origin).addScaledVector(ray.ray.direction,Math.max(.05,hit.distance-.18));
  }
  return {add,pushOut,constrainCamera};
}
