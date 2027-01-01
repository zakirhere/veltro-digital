'use strict'
;(() => {
  const el = id => document.getElementById(id)
  const groups = {
    capitalInputs: [
      ['capital','Your investment ₹',1500000,1], ['cash','Working capital ₹',150000],
      ['setup','Initial setup ₹',0], ['price','Landed cost ₹ / kg',60,0.01],
      ['rent','Rent ₹ / kg / month',4], ['target','Your target ROI %',20,0,10000]
    ],
    costInputs: [
      ['yard','Storage ₹',6000], ['staff','Salaries & labour ₹',0], ['haul','Transport ₹',3000],
      ['repair','Repairs ₹',2000], ['ads','Marketing ₹',1000], ['other','Other expenses ₹',1000]
    ],
    taxInputs: [
      ['bad','Uncollected rent %',2], ['variable','Other costs % of rent',0],
      ['wear','Reserve % of stock cost',3], ['tax','Business tax %',25],
      ['retain','Profit retained %',0], ['personal','Personal tax %',0]
    ],
    splitInputs: [
      ['owner','Zakir %',70], ['ayaz','Ayaz %',20], ['mohsin','Mohsin %',10],
      ['loss','Your share of losses %',100]
    ]
  }
  const controls = {utilisation: el('utilisation')}
  for (const [group, specs] of Object.entries(groups)) {
    for (const [id, title, initial, min = 0, max = title.includes('%') ? 100 : 1e10] of specs) {
      const label = document.createElement('label')
      const input = document.createElement('input')
      Object.assign(input, {type:'number', min, max, step:'any', required:true, defaultValue:initial, id:'roi-'+id})
      controls[id] = input
      label.append(title,input)
      el(group).append(label)
    }
  }
  const read = () => Object.fromEntries(Object.entries(controls).map(([k,v]) => [k,v.valueAsNumber]))
  const money = n => '₹' + n.toLocaleString('en-IN',{maximumFractionDigits:2})
  const pct = n => n.toFixed(2) + '%'
  function forecast(a, utilisation = a.utilisation) {
    const stock = a.capital - a.cash - a.setup
    const kg = stock / a.price
    const capacity = kg * a.rent * 12
    const billed = capacity * utilisation / 100
    const costs = 12 * (a.yard+a.staff+a.haul+a.repair+a.ads+a.other)
    const preTax = billed * (1-(a.bad+a.variable)/100) - costs
    const tax = Math.max(0, preTax)*a.tax/100
    const reserve = stock*a.wear/100
    const net = preTax-tax-reserve
    const pool = Math.max(0,net)*(1-a.retain/100)
    const owner = pool*a.owner/100
    const take = owner*(1-a.personal/100)+Math.min(0,net)*a.loss/100
    return {stock,kg,capacity,billed,costs,preTax,tax,reserve,net,pool,owner,take,roi:100*take/a.capital}
  }
  function minimum(a, test) {
    if (test(forecast(a,0))) return '0%'
    if (!test(forecast(a,100))) return 'Above capacity'
    let lo=0, hi=1000
    while (hi-lo>1) {
      const mid=Math.floor((lo+hi)/2)
      if (test(forecast(a,mid/10))) hi=mid
      else lo=mid
    }
    return (hi/10).toFixed(1)+'%'
  }
  function problem(a) {
    if (Object.values(controls).some(c=>!c.validity.valid)) return 'Check the highlighted assumptions. Enter non-negative amounts and valid percentages.'
    if (a.cash+a.setup>=a.capital) return 'Working capital and setup must leave funds for stock.'
    if (a.bad+a.variable>100) return 'Uncollected rent and variable costs exceed 100% of rent.'
    if (Math.abs(a.owner+a.ayaz+a.mohsin-100)>1e-8) return 'Partner shares must add up to 100%.'
    return ''
  }
  const line = (key,value,cls='') => '<div class="line '+cls+'"><span>'+key+'</span><b>'+value+'</b></div>'
  function render() {
    const a=read(), error=problem(a), panel=el('roiSummary'), detail=el('breakdown')
    el('utilText').textContent=a.utilisation+'%'
    el('keepCase').disabled=!!error
    detail.hidden=!!error
    if (error) { panel.textContent=error; el('mobileROI').textContent=error; return }
    const f=forecast(a), goal=a.capital*a.target/100, gap=f.take-goal
    el('mobileROI').textContent='Net ROI '+pct(f.roi)+' · '+money(f.take)+' / year'
    panel.innerHTML='<h2>Your annual net ROI</h2><strong class="'+(gap>=0?'met':'')+'">'+pct(f.roi)+'</strong>'+
      '<p>'+money(Math.abs(gap))+(gap>=0?' above or at ':' short of ')+pct(a.target)+' target</p>'+
      line(f.take<0?'Your annual loss':'Your annual payout',money(f.take))+
      line('Monthly equivalent',money(f.take/12))+
      line('Break-even utilisation',minimum(a,x=>x.net>=0))+
      line('Utilisation for target',minimum(a,x=>x.take>=goal))
    detail.innerHTML='<h2>Annual breakdown</h2>'+
      line('Stock investment',money(f.stock))+
      line('Estimated inventory',(f.kg/1000).toFixed(2)+' t')+
      line('Rent at full use',money(f.capacity))+
      line('Rent billed',money(f.billed),'subtotal')+
      line('Uncollected rent',money(f.billed*a.bad/100))+
      line('Variable costs',money(f.billed*a.variable/100))+
      line('Operating expenses',money(f.costs))+
      line('Pre-tax profit',money(f.preTax),'subtotal')+
      line('Business tax',money(f.tax))+line('Replacement reserve',money(f.reserve))+
      line('Business surplus',money(f.net),'subtotal')+
      line('Retained earnings',money(Math.max(0,f.net)-f.pool))+
      line('Available to partners',money(f.pool),'subtotal')+
      line('Zakir before personal tax',money(f.owner))+
      line('Ayaz',money(f.pool*a.ayaz/100))+line('Mohsin',money(f.pool*a.mohsin/100))+
      line('Your personal tax',money(f.owner*a.personal/100))+
      '<small>One steady year, funded entirely by you. Setup and working capital reduce the stock budget. ROI uses your full investment and excludes resale and capital appreciation.</small>'
  }
  const key='veltro.roi.scenarios.v1'
  function load(a) {
    for (const [k,c] of Object.entries(controls)) c.value=a[k]??c.defaultValue
    render()
    el('roi').scrollIntoView()
  }
  function scenarios() {
    const list=JSON.parse(localStorage.getItem(key)||'[]')
    if (!Array.isArray(list)) throw Error()
    return list
  }
  function drawCases() {
    el('cases').replaceChildren()
    try {
      for (const item of scenarios()) {
        const row=document.createElement('div'), open=document.createElement('button'), remove=document.createElement('button')
        open.className='alt'
        open.textContent=item.name+' · '+pct(forecast(item.data).roi)
        open.onclick=()=>{load(item.data);el('caseStatus').textContent='Loaded '+item.name}
        remove.className='delete'
        remove.textContent='Remove'
        remove.onclick=()=>{
          if (!confirm('Remove saved scenario “'+item.name+'” from this browser?')) return
          try {
            localStorage.setItem(key,JSON.stringify(scenarios().filter(v=>v.id!==item.id)))
            drawCases()
          } catch { el('caseStatus').textContent='Could not remove scenario.' }
        }
        row.append(open,remove)
        el('cases').append(row)
      }
    } catch { el('caseStatus').textContent='Browser storage unavailable. Calculations still work.' }
  }
  el('keepCase').onclick=()=>{
    const name=el('caseName').value.trim()
    if (!name) { el('caseStatus').textContent='Enter a scenario name.'; el('caseName').focus(); return }
    try {
      localStorage.setItem(key,JSON.stringify([{name,data:read(),id:Date.now()},...scenarios()]))
      el('caseName').value=''
      el('caseStatus').textContent='Saved '+name
      drawCases()
    } catch { el('caseStatus').textContent='Unable to save in this browser.' }
  }
  el('resetROI').onclick=()=>{load({});el('caseStatus').textContent=''}
  for (const c of Object.values(controls)) c.addEventListener('input',render)
  render()
  drawCases()
})()
