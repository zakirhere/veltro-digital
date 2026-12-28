// Concept artwork only. Dimensions are screen coordinates.
const ctx=document.querySelector('canvas').getContext('2d')
ctx.scale(2,2)
function line(a,b,width,color){
  ctx.beginPath()
  ctx.moveTo(...a)
  ctx.lineTo(...b)
  ctx.strokeStyle=color
  ctx.lineWidth=width
  ctx.stroke()
}
for(let i=0;i<600;i+=25){
  line([0,i],[600,i],.6,'#ffffff14')
  line([i,0],[i,550],.6,'#ffffff14')
}
const point=(x,y,z)=>[65+x*120+y*110,390+x*39-y*64-z*99]
function tube(a,b){
  const start=point(...a),end=point(...b)
  line(start,end,6,'#7492a9')
  line(start,end,3,'#e3f1fa')
}
for(let y=1;y>=0;y--){
  for(let x=0;x<=3;x++){
    tube([x,y,0],[x,y,3.96])
    line(point(x-.09,y,0),point(x+.09,y,0),7,'#d8e8ef')
    for(let z=1;z<=3;z++){
      if(x<3)tube([x,y,z],[x+1,y,z])
      if(y)tube([x,y,z],[x,0,z])
      if(!y && x===0){
        for(let j=0;j<10;j++){
          const offset=(j+.5)/10
          line(point(0,offset,z+.05),point(3,offset,z+.05),7,j%2?'#ff853e':'#f47127')
        }
        line(point(0,0,z),point(3,0,z),9,'#bc481b')
      }
      line(point(x,y,z-.05),point(x,y,z+.06),10,'#acc6d5')
    }
    if(x<3){
      tube([x,y,3.9],[x+1,y,3.9])
      tube([x,y,3.5],[x+1,y,3.5])
      if(x!==1)for(let z=0;z<3;z++)tube([x+z%2,y,z],[x+1-z%2,y,z+1])
    }
  }
}
const form=document.querySelector('form')
const result=document.querySelector('#result')
const draft=result.querySelector('textarea')
const copy=document.querySelector('#copy')
function resetDraft(){result.hidden=true}
form.oninput=resetDraft
document.querySelectorAll('#equipment article a').forEach((link,index)=>{
  link.onclick=()=>{
    form.elements.Equipment.selectedIndex=index+1
    resetDraft()
  }
})
form.onsubmit=event=>{
  event.preventDefault()
  draft.value='Hello Veltro, please quote for the following rental.\n'+
    Array.from(new FormData(form)).filter(([,v])=>v.trim()).map(([k,v])=>k+': '+v).join('\n')
  copy.textContent='Copy enquiry'
  result.hidden=false
  draft.focus()
}
copy.onclick=async()=>{
  try{
    await navigator.clipboard.writeText(draft.value)
    copy.textContent='Copied'
  }catch{
    draft.select()
    copy.textContent='Select Copy from your device menu'
  }
}
