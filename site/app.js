'use strict';
const content = document.querySelector('#content');
const query = document.querySelector('#search');
const dates = document.querySelector('#date');
const labels = {attempts:'Pass attempts',completions:'Pass completions',passing_yards:'Passing yards',passing_interceptions:'Interceptions',passing_tds:'Passing touchdowns',carries:'Rushing attempts',rushing_yards:'Rushing yards',targets:'Targets',receptions:'Receptions',receiving_yards:'Receiving yards'};
const timeZone = 'America/Chicago';
const dateKey = date => new Intl.DateTimeFormat('en-CA',{timeZone,year:'numeric',month:'2-digit',day:'2-digit'}).format(date);
const time = value => new Intl.DateTimeFormat('en-US',{timeZone,month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'}).format(new Date(value));
const esc = value => String(value ?? '—').replace(/[&<>"']/g, x => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[x]);
const pct = value => value == null ? '—' : (value * 100).toFixed(1) + '%';
const pair = ([value,n]) => value == null ? '—' : value + ' (' + n + ')';
const table = (headers,rows,highlight = [], renderCell = null, cellIndex = -1) => '<div class="tables"><table><thead><tr>' + headers.map(h=>'<th scope="col">'+esc(h)+'</th>').join('') + '</tr></thead><tbody>' + rows.map((row,index)=>'<tr'+(highlight[index]?' class="top"':'')+'>'+row.map((cell,column) => '<td>'+(renderCell && column===cellIndex ? renderCell(cell) : esc(cell))+'</td>').join('')+'</tr>').join('') + '</tbody></table></div>';
const teamLogo = team => '<img alt="" width="32" height="32" loading="lazy" src="https://a.espncdn.com/i/teamlogos/nfl/500/'+encodeURIComponent(({LA:'lar',JAX:'jax',WAS:'wsh'})[team] ?? team.toLowerCase())+'.png">'+esc(team);
let board, view = 'today';
function attemptComparison(history) {
  const newest = [...history].reverse();
  const actual = newest.slice(0, 5);
  const qualifying = newest.filter(game => game.attempts >= 15).slice(0, 5);
  const average = games => games.length
    ? (games.reduce((sum, game) => sum + game.attempts, 0) / games.length).toFixed(1)
    : '—';
  const describe = (game, markSkipped) => game
    ? game.date + ' ' + (game.home ? 'vs ' : 'at ') + game.opponent + ' · ' + game.attempts +
      (markSkipped && game.attempts < 15 ? ' (skipped)' : '')
    : '—';
  const rows = Array.from({length: Math.max(actual.length, qualifying.length)}, (_, index) =>
    [describe(actual[index], true), describe(qualifying[index], false)]
  );
  rows.push(['Average ' + average(actual) + ' (n=' + actual.length + ')',
    'Average ' + average(qualifying) + ' (n=' + qualifying.length + ')']);
  return '<h3>Pass attempts by game</h3>' +
    '<p class="muted">Newest first. The model skips games with fewer than 15 attempts and needs at least three qualifying games for a projection.</p>' +
    table(['Actual last 5 games', 'Model’s last 5 qualifying games'], rows);
}
function readiness(p, game) {
  const status = p.injury?.status;
  const report = status
    ? '<p><strong>'+esc(status)+'</strong> · '+esc(time(p.injury.date))+'<br>'+
      esc(p.injury.shortComment||'Status update available.')+
      ' <a href="https://www.espn.com/nfl/injuries">ESPN injury report</a></p>'
    : '<p class="muted">No player-specific status update in the injury feed.</p>';
  const usage = p.snap_share != null
    ? 'Last-five offensive snap share: '+pct(p.snap_share)+'. '
    : '';
  const targets = p.target_share != null
    ? 'Season targets per team pass attempt: '+pct(p.target_share)+'.'
    : '';
  const seattleNote = game.id==='2026_12_SEA_SF' && p.name==='Jaxon Smith-Njigba'
    ? '<p><strong>Quarterback and offensive line</strong> · '+esc(time('2026-11-27T23:04:00Z'))+
      '<br>Seattle reported Sam Darnold was set to return. Right tackle Abraham Lucas and left guard Quenton Nelson were ruled out. '+
      'This updates Seattle’s passing context. The report supplied no verified change to Smith-Njigba’s routes or targets. '+
      '<a href="https://www.seahawks.com/news/week-12-injury-report-seahawks-at-49ers">Official Seahawks report</a></p>'
    : '';
  return '<details><summary>Game-Day Readiness</summary>'+report+seattleNote+
    (usage||targets?'<p class="muted">'+esc(usage+targets)+'</p>':'')+'</details>';
}
function player(p, game) {
  const keys=Object.keys(p.markets);
  const pRows=keys.map(key=>{
    const m=p.markets[key], h=m.history;
    return [labels[key],m.projection,m.offer ? m.offer.line+' ('+(m.offer.over??'—')+' / '+(m.offer.under??'—')+')' : null,m.method,pair(h.season),pair(h.last3),pair(h.last5),pair(h.last10),h.median,h.sd,pair(h.home),pair(h.away),pair(h.opponent)];
  });
  const notes=[p.pos==='QB' ? 'Projected starter' : 'Depth rank '+p.depth_rank,p.injury.status,p.injury.shortComment,p.roster_week && 'Roster week '+p.roster_week,p.snap_share!=null && 'Last-five offensive snap share '+pct(p.snap_share),p.target_share!=null && 'Targets per team pass attempt '+pct(p.target_share)].filter(Boolean);
  const logRows=[...p.history].reverse().map(r=>[r.date,r.team,r.opponent,...keys.map(k=>r[k])]);
  return '<details class="player"><summary>'+esc(p.name)+' · '+esc(p.team)+' '+esc(p.pos)+'</summary><p class="muted">'+notes.map(esc).join(' · ')+'</p>'+
    readiness(p,game)+
    (p.pos==='QB' ? attemptComparison(p.history) : '')+
    table(['Market','Projection','Book line (O/U prices)','Model','Season (n)','Last 3 (n)','Last 5 (n)','Last 10 (n)','Median','SD','Home (n)','Away (n)','vs. opponent (n)'],pRows)+
    '<details><summary>Game logs</summary>'+table(['Date','Team','Opponent',...keys.map(k=>labels[k])],logRows)+'</details>'+
    '<details><summary>Opportunities by score state</summary>'+table(['Market','Leading','Tied','Trailing'],['attempts','carries','targets'].filter(k=>keys.includes(k)).map(k=>[labels[k],...['leading','tied','trailing'].map(s=>p.splits[s+'_'+k]??0)]))+'</details></details>';
}
function matchup(g) {
  const term=query.value.trim().toLowerCase();
  const players=g.players.filter(p=>[p.name,p.team,p.pos].some(v=>v.toLowerCase().includes(term)));
  if(term && !players.length)return '';
  const injuries = Object.entries(g.teams).map(([team,t])=>'<h3>'+esc(team)+'</h3><p class="muted">'+esc(t.coach||'Coach unavailable')+' · Depth chart '+esc(t.chart?time(t.chart):'unavailable')+'</p>'+
    table(['Offensive context','Value'],Object.entries(t.context).map(([key,value])=>[key,/share|rate/.test(key)?pct(value):value]))+
    table(['Defensive allowance','Value','Rank among reporting teams'],Object.entries(t.defense).map(([key,value])=>[labels[key]??key,key==='INT per attempt'?pct(value):value,t.rank[key]]))+
    table(['Player','Position','Status','Reported','Update'],t.injuries.map(i=>[i.name,i.position,i.status,time(i.date),i.shortComment]))).join('');
  const quarterbacks=players.filter(p=>p.pos==='QB').map(p=>p.team+' · '+p.name);
  return '<article class="card"><h2 class="match">'+teamLogo(g.away)+' <span>at</span> '+teamLogo(g.home)+'</h2><p class="muted">'+esc(time(g.kickoff))+' · '+esc(g.stadium||'Venue unavailable')+' · '+esc(g.roof||'Roof status unavailable')+(g.score[0]?' · Final '+esc(g.score.join('–')):'')+'</p>'+
    (quarterbacks.length?'<p><strong>Projected QBs</strong> '+quarterbacks.map(esc).join(' / ')+'</p>':'')+
    (injuries?'<details><summary>Defense, coaching and availability</summary>'+injuries+'</details>':'')+
    (players.length?'<h3>Player projections</h3>'+players.map(p=>player(p,g)).join(''):'<p class="muted">Pregame board unavailable for this game. Check the receipt archive for saved forecasts.</p>')+'</article>';
}
const directionHeaders = ['Too high: count / avg miss','Too low: count / avg miss','Exact','Avg signed error'];
function directionCells(result) {
  if (!result) return ['—','—','—','—'];
  const formatMiss = (n, avg) => n + ' / ' + (avg ?? '—');
  return [formatMiss(result.high_n,result.high_avg),formatMiss(result.low_n,result.low_avg),
    result.exact_n,result.bias > 0 ? '+'+result.bias : result.bias];
}
function accuracy(){
  const entries=Object.entries(board.metrics).sort((a,b)=>(b[1].skill??-Infinity)-(a[1].skill??-Infinity));
  const metrics=entries.map(([k,m])=>[labels[k],m.method,m.selection_n,m.holdout_n,m.holdout_mae[m.method],m.holdout_mae.season,pct(m.skill),...directionCells(m.holdout_direction?.[m.method])]);
  const live=Object.keys(labels).map(k=>{const m=board.tracker[k]||{};return [labels[k],m.n??0,m.wins??0,m.losses??0,m.pushes??0,pct(m.hit_rate),m.mae,m.baseline_mae]});
  return '<h2>Historical walk-forward validation</h2><p class="note">Holdout starts at Week '+esc(board.holdout_week)+'. Sorted by mean absolute error improvement over the season-average baseline. Sample includes players with three prior recorded games who appeared in the test game. This is a conditional-on-appearance test. For signed error, positive means forecasts ran high and negative means they ran low.</p>'+table(['Market','Selected model','Selection n','Holdout n','Model MAE','Baseline MAE','Relative skill',...directionHeaders],metrics)+
    '<h2>Graded pregame receipts</h2><p class="muted">Probabilities, calibration and verified Kambi line results are unavailable.</p>'+table(['Market','Graded projections','Wins','Losses','Pushes','Hit rate','Model MAE','Baseline MAE'],live);
}
function propKey(game, player, market) {
  return [game, player, market].join(':');
}
function topProps(games, saved) {
  const latest = new Map();
  for (const receipt of saved) {
    if (!latest.has(receipt.game) || receipt.capture > latest.get(receipt.game).capture) {
      latest.set(receipt.game, receipt);
    }
  }
  const entries = [...latest.values()].flatMap(r =>
    r.rows.map(row => ({...row, game: r.game, matchup: r.matchup, kickoff: r.kickoff, capture: r.capture}))
  );
  for (const g of games) {
    if (latest.has(g.id)) continue;
    for (const p of g.players) {
      for (const [market, forecast] of Object.entries(p.markets)) {
        entries.push({...forecast, game:g.id, matchup:g.away+' at '+g.home, kickoff:g.kickoff,
          id:p.id, player:p.name, team:p.team, market});
      }
    }
  }
  return entries.flatMap(row => {
    if (row.market === 'targets') return [];
    const metric = board.metrics[row.market];
    const mae = metric?.holdout_mae?.[row.method];
    if (!(row.projection > 0) || !Number.isFinite(mae) || !(metric.holdout_n > 0)) return [];
    return [{...row, mae, n:metric.holdout_n, relativeError:mae/row.projection}];
  }).sort((a,b) => a.relativeError-b.relativeError || b.n-a.n ||
    a.player.localeCompare(b.player) || a.market.localeCompare(b.market) ||
    propKey(a.game,a.id,a.market).localeCompare(propKey(b.game,b.id,b.market))).slice(0,10);
}
const comparisonLines = new Map();
function hitRateSummary(values, line, projection) {
  if (line == null) return 'Enter a line to compare.';
  const under = projection < line;
  const direction = projection === line ? 'Over history · Projection equals line' : under ? 'Under' : 'Over';
  const summarize = size => {
    const games = values.slice(-size);
    if (!games.length) return 'unavailable';
    const hits = games.filter(value => under ? value < line : value > line).length;
    const pushes = games.filter(value => value === line).length;
    const percent = Math.round(100 * hits / games.length);
    return hits+'/'+games.length+' ('+percent+'%)'+(pushes?' · '+pushes+' push'+(pushes===1?'':'es'):'');
  };
  return direction+' '+line+' · Last 10: '+summarize(10)+' · Last 5: '+summarize(5);
}
function offerDetails(offer) {
  if (!offer) return '';
  const price = value => value == null ? "unavailable" : Number(value)>0 ? '+'+Number(value) : String(value);
  return '<small><a href="'+esc(offer.source)+'">'+esc(offer.book)+'</a> · Over '+esc(price(offer.over))+
    ' · Under '+esc(price(offer.under))+' · Checked '+esc(time(offer.retrieved))+'</small>';
}
function propLineCell({row, game, player}) {
  const key = propKey(row.game,row.id,row.market);
  const values = row.recent_values ?? board.receipt_history?.[key] ??
    (player?.history ?? []).filter(log=>log.start < row.kickoff)
      .map(log=>log[row.market]).filter(Number.isFinite);
  const screenshotLine = game?.date === '2026-11-29' && row.player === 'Jaxon Smith-Njigba' &&
    row.market === 'receiving_yards' ? 96.5 : null;
  const liveOffer = player?.markets[row.market]?.offer;
  const offer = liveOffer ?? row.offer;
  const savedLine = offer?.line ?? (Number.isFinite(row.line) ? row.line : screenshotLine);
  const input = comparisonLines.get(key) ?? (savedLine ?? '');
  const line = input === '' ? null : Number(input);
  const source = offer ? '' : Number.isFinite(row.line) ? 'Archived line' : screenshotLine != null ? 'Line from your Nov. 29 screenshot' : '';
  const bookStatus = offer ? '<strong>'+ (!liveOffer && row.offer ? 'Archived book line ' : 'Current book line ')+esc(offer.line)+'</strong><br>'+offerDetails(offer) : '<strong>Book line unavailable</strong>';
  return bookStatus+'<label>Compare line<input type="number" step="any" inputmode="decimal" data-prop-line="'+esc(key)+
    '" data-history="'+esc(JSON.stringify(values))+'" data-projection="'+esc(row.projection)+
    '" value="'+esc(input)+'"></label>'+(source?'<small>'+esc(source)+'</small>':'')+
    '<p class="muted" data-hit-summary aria-live="polite">'+esc(hitRateSummary(values,line,row.projection))+'</p>';
}
function topPropsTable(ranked, receiptView = false) {
  if (!ranked.length) return '';
  return '<section class="card"><h2>Top '+ranked.length+' player prop projections</h2>'+
    '<p class="muted">Across supported markets other than Targets. Lower historical holdout error relative to the projected stat ranks higher. This is a forecast ranking. Sportsbook edges and hit probabilities require verified lines and calibration. Historical rankings use the latest available validation data. Miss counts and sizes describe the market model across its holdout sample. A positive signed error means forecasts ran high.</p>'+
    table(['Rank','Player','Matchup','Prop','Projection','Book line and historical hits','Holdout average error','Holdout n',...directionHeaders],
      ranked.map((row,index) => [
        index===0?'1 · Top projection':index+1,row.player+' · '+row.team,row.matchup,labels[row.market],
        row.projection,
        {row,receiptView,game:board.games.find(game=>game.id===row.game),player:board.games.find(game=>game.id===row.game)?.players.find(p=>p.id===row.id)},
        row.mae,row.n,...directionCells(board.metrics[row.market]?.holdout_direction?.[row.method])
      ]), ranked.map(() => true), propLineCell, 5)+'</section>';
}
function receipts(){
  const date=dates.value;
  const saved=board.receipts.filter(r=>r.date===date).sort((a,b)=>
    Date.parse(a.kickoff)-Date.parse(b.kickoff) || a.game.localeCompare(b.game) || Date.parse(b.capture)-Date.parse(a.capture));
  if(!saved.length)return '<h2>Pregame receipts and results</h2><p class="note">No pregame snapshot was captured for this date.</p>';
  const ranked=topProps([],saved);
  const ranks=new Map(ranked.map((row,index)=>[propKey(row.game,row.id,row.market)+':'+row.capture,index+1]));
  const receiptRank=(receipt,row)=>ranks.get(propKey(receipt.game,row.id,row.market)+':'+receipt.capture);
  return '<h2>Pregame receipts and results</h2>'+topPropsTable(ranked,true)+saved.map(r=>'<article class="card"><h3>'+esc(r.matchup)+' · '+esc(time(r.kickoff))+'</h3><p class="muted">Captured '+esc(time(r.capture))+' · '+esc(r.edition==='early'?'Early pregame':'Pregame')+' · Model '+esc(r.version)+'</p>'+
    (!r.rows.some(row=>row.line!=null)?'<p class="note">Projection-only snapshot. No sportsbook lines were captured in this edition. See the newer pregame edition when available.</p>':'')+
    table(['Player','Pos','Market','Projection','Archived line','Direction','Probability','Actual','Error','W/L/P','Volume error','Efficiency error','Book line and historical hits'],r.rows.map(row=>{
      const result=board.results[r.game+':'+r.capture+':'+row.id+':'+row.market]||{};
      const rank=receiptRank(r,row);
      const game=board.games.find(game=>game.id===r.game);
      return [row.player+(rank?' · #'+rank:''),row.position,labels[row.market],row.projection,row.line,row.direction,pct(row.probability),result.actual,result.error,result.settlement,result.volume_error,result.efficiency_error,
        {row:{...row,game:r.game,kickoff:r.kickoff},game,
          player:game?.players.find(p=>p.id===row.id),receiptView:true}];
    }), r.rows.map(row=>Boolean(receiptRank(r,row))), propLineCell, 12)+'</article>').join('');
}
function render(){
  if(!board)return;
  const today=dateKey(new Date());
  const tomorrowDate=new Date(today+'T12:00:00Z'); tomorrowDate.setUTCDate(tomorrowDate.getUTCDate()+1);
  const useDate=view==='previous'||view==='receipts';
  document.querySelector('#date-label').hidden=!useDate;
  query.parentElement.hidden=view==='receipts'||view==='accuracy';
  document.querySelector('#print').hidden=view!=='receipts';
  if (useDate){
    const values=[...new Set([...board.games.map(g=>g.date),...board.receipts.map(r=>r.date)])].filter(d=>view==='receipts'?d<=today:d<today).sort().reverse();
    const selected=dates.value;
    dates.replaceChildren(...values.map(d=>new Option(d,d)));
    if(values.includes(selected))dates.value=selected;
  }
  if(view==='accuracy'){content.innerHTML=accuracy();return;}
  if(view==='receipts'){content.innerHTML=receipts();return;}
  const day = view==='today'?today:view==='tomorrow'?dateKey(tomorrowDate):dates.value;
  const games=board.games.filter(g=>g.date===day);
  content.innerHTML='<h2>'+esc(day||'Slate')+' · '+games.length+' matchups</h2><p class="note">'+esc(board.kambi)+'</p>'+
    (!query.value.trim()?topPropsTable(topProps(games,board.receipts.filter(r=>r.date===day))):'')+
    (games.map(matchup).join('')||'<p class="muted">No matching games or players.</p>');
}
async function load(){
  try{
    const response=await fetch('data/board.json',{cache:'no-store'});
    if(!response.ok)throw new Error('HTTP '+response.status);
    const updated=await response.json();
    if(board && updated.generated===board.generated)return;
    board=updated;
    const stale=Date.now()-Date.parse(board.generated)>6*3600000;
    const failed=Object.entries(board.sources).filter(([,m])=>m.error).map(([k])=>k);
    document.querySelector('#freshness').textContent=(stale?'Stale board · ':'')+'Updated '+time(board.generated)+' · Latest stats '+(board.latest_stat_date||'unavailable')+(failed.length?' · Feed failures: '+failed.join(', '):'');
    document.querySelector('#sources').innerHTML='<p class="muted">Projections use player history and team/opponent opportunity. The selection period compares season mean, last-five mean and opportunity-based forecasts. QB live projections require three games with at least 15 attempts. Historical splits use the current season. Missing fields appear as dashes.</p>'+
      Object.entries(board.sources).map(([name,s])=>'<p><a href="'+esc(s.url)+'">'+esc(name)+'</a> · '+esc(time(s.retrieved))+(s.modified?' · Modified '+esc(s.modified):'')+(s.error?' · Unavailable':'')+'</p>').join('');
    render();
  }catch(error){
    if(!board)content.textContent='The data board could not load. '+error.message;
  }
}
document.querySelectorAll('nav button').forEach(button=>button.addEventListener('click',()=>{
  view=button.dataset.view;
  for(const other of document.querySelectorAll('nav button'))other.setAttribute('aria-pressed',String(other===button));
  render();
}));
query.addEventListener('input',render);
content.addEventListener('input',event=>{
  const input=event.target;
  if (!input.matches('[data-prop-line]')) return;
  comparisonLines.set(input.dataset.propLine,input.value);
  input.closest('td').querySelector('[data-hit-summary]').textContent=hitRateSummary(
    JSON.parse(input.dataset.history), Number.isFinite(input.valueAsNumber)?input.valueAsNumber:null,
    Number(input.dataset.projection)
  );
});
dates.addEventListener('change',render);
document.querySelector('#print').addEventListener('click',()=>window.print());
load();
setInterval(load,300000);
