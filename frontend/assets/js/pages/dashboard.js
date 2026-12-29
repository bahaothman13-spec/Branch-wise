'use strict';
(async () => {
  const {api,$,init,branches,table,error,clear,language,safe,ui}=BW;
  const {tr}=BWUI;
  function recommendationName(type){
    if(type==='PURCHASE')return tr('Purchase','شراء');
    if(type==='TRANSFER')return tr('Transfer','تحويل');
    return BWUI.label(type);
  }
  const {svg,icon}=BWUI;
  const box='M12 2 2 7v10l10 5 10-5V7L12 2ZM2 7l10 5 10-5M12 12v10M7 4.5l10 5';
  const sparkle='M10 2Q10 11 1 12Q10 13 10 22Q11 13 20 12Q11 11 10 2ZM19 2v6m-3-3h6';
  function decorate(){
    const icons=['M3 6a7 3 0 1 0 14 0 7 3 0 1 0-14 0M3 6v11q0 3 7 3M3 11q0 3 6 3m8-8v3M22 16a5 5 0 1 1-10 0 5 5 0 1 1 10 0',box,'M12 3 1 21h22ZM12 10v4m0 3v.2','M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9l6 6m0-6-6 6'];
    document.querySelectorAll('.stat-icon').forEach((node,i)=>node.append(icon(icons[i])));
    document.querySelector('.insights h3').before(icon(sparkle));
  }
  const money=n=>Number(n).toLocaleString('en-US',{minimumFractionDigits:3,maximumFractionDigits:3});
  const date=d=>[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
  let frame,seq=0,series;
  function metrics(data){
    cancelAnimationFrame(frame);
    const start=performance.now();
    const animate=!matchMedia('(prefers-reduced-motion: reduce)').matches;
    const values=[data.sales_value,new Set(data.inventory.map(x=>x.product_id)).size,data.low_stock_count,data.out_of_stock_count];
    function tick(now){
      const t=animate?Math.max(0,Math.min(1,(now-start)/600)):1;
      const fraction=1-(1-t)**3;
      ['salesValue','productsValue','lowStockValue','outStockValue'].forEach((id,i)=>{
        const v=values[i];
        $(id).textContent=v==null?'—':i?Math.round(v*fraction):money(v*fraction)+' '+tr('JOD','د.أ');
      });
      if(t<1) frame=requestAnimationFrame(tick);
    }
    tick(start);
  }
  function draw(){
    const host=$('salesChart'),w=host.clientWidth,h=host.clientHeight;
    if(!w||!h) return;
    host.replaceChildren();
    if(series===null)return;
    if(!series?.length){
      host.append(ui('p',series?'No sales in this period.':'Sales values unavailable for this role.',series?'لا توجد مبيعات في هذه الفترة.':'قيم المبيعات غير متاحة لهذا الدور.','empty'));
      return;
    }
    const canvas=svg('svg',{viewBox:'0 0 '+w+' '+h,role:'img','aria-label':tr('Daily sales in JOD','المبيعات اليومية بالدينار الأردني')},host);
    const gradient=svg('linearGradient',{id:'area',x2:0,y2:1},svg('defs',{},canvas));
    for(const [offset,opacity] of [[0,.34],[1,.015]])svg('stop',{offset,'stop-color':'#10bc75','stop-opacity':opacity},gradient);
    const max=Math.max(1,...series.map(r=>Number(r.sales_value)));
    const step=10**Math.floor(Math.log10(max/4));
    const unit=Math.ceil(max/4/step)*step;
    const left=w<330?43:55,right=w-20,bottom=h-30;
    const x=i=>left+(right-left)*(series.length===1 ? 0.5 : i/(series.length-1));
    const y=v=>bottom-(bottom-15)*v/(4*unit);
    const label=(a,b,t,anchor='middle')=>svg('text',{x:a,y:b,'text-anchor':anchor},canvas).textContent=t;
    for(let i=0;i<=4;i++){
      const v=i*unit,py=y(v);
      svg('path',{d:'M'+left+' '+py+'H'+right,stroke:'#d8e5df','stroke-dasharray':'4 4'},canvas);
      label(left-8,py+4,new Intl.NumberFormat('en',{notation:'compact',maximumFractionDigits:2}).format(v),'end');
    }
    const ticks=Math.min(series.length,Math.max(2,Math.floor((right-left)/65)));
    for(let j=0;j<ticks;j++){
      const i=ticks===1?0:Math.round(j*(series.length-1)/(ticks-1));
      label(x(i),h-6,series[i].day.slice(5));
    }
    const group=svg('g',{class:'plot'},canvas);
    // Keep each curve between its two daily values without overshooting peaks.
    let line='M'+x(0)+' '+y(series[0].sales_value);
    for(let i=1;i<series.length;i++){
      const a=x(i-1),b=x(i),before=y(series[i-1].sales_value),after=y(series[i].sales_value);
      const bend=(b-a)*.36;
      line+=' C'+(a+bend)+' '+before+' '+(b-bend)+' '+after+' '+b+' '+after;
    }
    svg('path',{d:line+'V'+bottom+'H'+x(0)+'Z',fill:'url(#area)'},group);
    svg('path',{d:line,stroke:'#009565','stroke-width':3,fill:'none','stroke-linejoin':'round'},group);
    const dot=svg('circle',{r:5,fill:'#009565',stroke:'white','stroke-width':2},group);
    const tip=safe('div','','tip');host.append(tip);
    function show(i){
      const r=series[i];
      dot.setAttribute('cx',x(i));dot.setAttribute('cy',y(r.sales_value));
      tip.textContent=r.day+' · '+money(r.sales_value)+' '+tr('JOD','د.أ');
      tip.style.left=Math.max(0,Math.min(w-tip.offsetWidth,x(i)-tip.offsetWidth/2))+'px';
      tip.style.top=(y(r.sales_value)<46?y(r.sales_value)+10:y(r.sales_value)-42)+'px';
    }
    const reset=()=>{show(series.length-1);tip.hidden=true;};
    reset();
    canvas.onpointermove=e=>{
      const ratio=(e.clientX-canvas.getBoundingClientRect().left-left)/(right-left);
      tip.hidden=false;
      show(Math.round(Math.min(1,Math.max(0,ratio))*(series.length-1)));
    };
    canvas.onpointerleave=reset;
  }
  try{
    const me=await init();
    decorate();
    const filter=$('bw-branch-filter');
    const bs=await branches(me,filter,{allowAll:true});
    $('branchNotice').hidden=me.role==='Owner';
    const name=id=>me.role==='Owner'?bs.find(b=>String(b.branch_id??b.id)===String(id))?.name??'#'+id:filter.selectedOptions[0].textContent;
    new ResizeObserver(draw).observe($('salesChart'));
    async function load(){
      const gen=++seq;
      let loaded=false;
      clear();
      const panel=$('bw-recommendations');
      panel.replaceChildren(ui('p','Loading…','جارٍ التحميل…'));
      try{
        const end=new Date(),start=new Date(end);
        const days={week:7,month:30,year:365}[$('periodSelect').value];
        start.setDate(start.getDate()-days+1);
        const data=(await api.get('/dashboard',{branch_id:filter.value,start_date:date(start),end_date:date(end)})).data;
        if(gen!==seq)return;
        loaded=true;
        metrics(data);
        const [alerts,daily]=document.querySelectorAll('tbody');
        const issues=data.inventory.filter(x=>x.stock_status!=='ok');
        table(alerts,issues.map(x=>[x.product_name,x.sku,x.available_qty,'',name(x.branch_id)]));
        issues.forEach((x,i)=>{
          const out=x.stock_status==='out';
          alerts.rows[i].cells[3].append(safe('span',BWUI.label(out?'Out of stock':'Low stock'),'pill '+(out?'out':'low')));
        });
        function empty(body,cols,text){
          const cell=body.insertRow().insertCell();
          cell.colSpan=cols;cell.textContent=text;cell.className='empty';
        }
        if(!issues.length)empty(alerts,5,tr('No inventory alerts.','لا توجد تنبيهات للمخزون.'));
        const rows=data.daily_sales;
        table(daily,(rows||[]).map(x=>[x.day,x.sale_count,money(x.sales_value)]));
        daily.closest('section, .dashboard-card').hidden=!rows;
        if(!rows?.length)empty(daily,3,tr('No sales in this period.','لا توجد مبيعات في هذه الفترة.'));
        $('summary').textContent=data.sales_value==null?'':tr('Daily average · ','المتوسط اليومي · ')+money(data.sales_value/days)+' '+tr('JOD','د.أ');
        series=rows;
        if(rows?.length){
          const lookup=new Map(rows.map(r=>[r.day,r]));
          series=Array.from({length:days},(_,i)=>{
            const d=new Date(start);d.setDate(d.getDate()+i);
            const day=date(d);
            return lookup.get(day)||{day,sales_value:0};
          });
        }
        draw();
        if(me.role==='Employee'){
          panel.replaceChildren(ui('p','Not available for this role','غير متاح لهذا الدور'));return;
        }
        const rec=(await api.get('/ai/recommendations',filter.value?{branch_id:filter.value}:{})).data;
        if(gen!==seq)return;
        panel.replaceChildren();
        for(const r of rec.slice(0,5)){
          const item=safe('div',undefined,'rec'),badge=safe('div',undefined,'rec-icon'),details=safe('div');
          badge.append(icon(box));
          details.append(safe('strong',r.product_name),safe('small',[recommendationName(r.recommendation_type),r.suggested_qty,r.branch_id?name(r.branch_id):null].filter(v=>v!=null).join(' · ')));
          item.append(badge,details);panel.append(item);
        }
        if(!rec.length)panel.append(ui('p','No saved recommendations.','لا توجد توصيات محفوظة.'));
        const a=ui('a','Forecasts and recommendations','التوقعات والتوصيات');
        a.href='/pages/demand-forecasting.html';panel.append(a);
      }catch(e){
        if(gen===seq){
          if(!loaded){
            cancelAnimationFrame(frame);
            document.querySelectorAll('.stat-value').forEach(node=>node.textContent='—');
            document.querySelectorAll('tbody').forEach(node=>node.replaceChildren());
            $('summary').textContent='';
            series=null;
            $('salesChart').replaceChildren();
          }
          panel.replaceChildren(ui('p','Unable to load data.','تعذّر تحميل البيانات.'));error(e);}
      }
    }
    filter.onchange=load;
    $('periodSelect').onchange=load;
    language($('languageButton'),load);
    await load();
  }catch(e){error(e);}
})();