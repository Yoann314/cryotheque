/* Habillage des appareils froids : cuve, joints, givre, battant, bloc moteur, laque, commandes, poignée. */
import * as THREE from "../../lib/three.module.min.js";
import { matiere, piece, profiles, temperatureAffichee, toile } from "../outils.js";

export function givre(){
  const map=toile("cristaux",384,576,g=>{
    const grad=g.createLinearGradient(0,0,410,580);
    grad.addColorStop(0,"#cedfe8");grad.addColorStop(0.45,"#eff6fa");grad.addColorStop(1,"#c1d5e0");
    g.fillStyle=grad;g.fillRect(0,0,384,576);
    let s=129;
    const hasard=()=> (s=s*48271%2147483647)/2147483647;
    for(let i=0;i<580;i++){
      const x=hasard()*384,y=hasard()*576;
      const bord=Math.min(x,384-x,y,576-y);
      if(bord>65 && hasard()<0.94)continue;
      g.save();g.translate(x,y);g.rotate(hasard()*Math.PI);
      const l=6+hasard()*28;g.lineWidth=0.46+hasard()*0.79;
      g.strokeStyle="rgba(255,255,255,"+(0.09+0.4*hasard())+")";g.beginPath();
      for(let j=0;j<6;j++){
        g.moveTo(0,0);g.lineTo(l,0);
        for(const cote of [-1,1])for(const u of [0.42,0.69]){
          g.moveTo(l*u,0);g.lineTo(l*(u+0.155),l*0.18*cote);
        }
        g.rotate(Math.PI/3);
      }
      g.stroke();g.restore();
    }
  });
  return new THREE.MeshStandardMaterial({map,roughness:0.64,metalness:0.04});
}
