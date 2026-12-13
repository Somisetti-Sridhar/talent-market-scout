'use strict';
(() => {
  const $ = id => document.getElementById(id);
  let runId, pauseKind, currentBrief, showAllSkills = false, evidenceFilter = null;
  const downloadUrls = [];
  const storageKey = 'talent-scout:last-brief:v1';
  const number = value => new Intl.NumberFormat('en-IN', {maximumFractionDigits:0}).format(value);
  const validNumber = value => typeof value === 'number' && Number.isFinite(value);
  const money = (value, currency) => {
    if (!validNumber(value)) return 'Not available';
    try { return new Intl.NumberFormat(currency === 'INR' ? 'en-IN' : 'en-US', {style:'currency', currency, maximumFractionDigits:0}).format(value); }
    catch { return `${currency || ''} ${number(value)}`.trim(); }
  };
  function node(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = String(text);
    return element;
  }
  function status(message, error = false, busy = false) {
    $('status').textContent = message;
    $('status').dataset.error = String(error);
    $('status').dataset.busy = String(busy);
  }
  function validBrief(brief) {
    return brief && typeof brief.summary === 'string' && brief.metrics && validNumber(brief.metrics.relevant_postings)
      && brief.metrics.relevant_postings >= 0 && Array.isArray(brief.insights) && Array.isArray(brief.sources)
      && brief.recommendations && brief.hiring_outlook && brief.run_notes
      && brief.insights.every(i => typeof i.finding === 'string' && ['High','Medium','Low'].includes(i.confidence) && Array.isArray(i.evidence_ids))
      && brief.sources.every(s => typeof s.id === 'string' && typeof s.title === 'string' && typeof s.url === 'string');
  }
  function safeUrl(value) {
    try { const url = new URL(value); return ['https:','http:'].includes(url.protocol) ? url.href : null; }
    catch { return null; }
  }
  function metric(label, value, note) {
    const group = node('div', 'metric');
    group.append(node('dt', '', label), node('dd', '', value), node('small', '', note));
    $('metrics').append(group);
  }
  function renderSkills() {
    const skills = Object.entries(currentBrief.metrics.skills || {}).filter(([,n]) => validNumber(n) && n > 0).sort((a,b) => b[1]-a[1] || a[0].localeCompare(b[0]));
    $('skillBars').replaceChildren();
    const total = currentBrief.metrics.relevant_postings;
    for (const [name, count] of skills.slice(0, showAllSkills ? skills.length : 7)) {
      const row = node('li', 'skill-row');
      const label = node('div', 'skill-label');
      const share = total ? Math.round(count / total * 100) : 0;
      label.append(node('span', 'skill-name', name), node('span', 'skill-count', `${count} of ${total} · ${share}%`));
      const track = node('div', 'bar-track');
      track.setAttribute('aria-hidden', 'true');
      const fill = node('div', 'bar-fill');
      fill.style.width = `${Math.max(0, Math.min(100, share))}%`;
      track.append(fill); row.append(label, track); $('skillBars').append(row);
    }
    if (!skills.length) $('skillBars').append(node('li', 'empty-state', 'No verified skill evidence in this sample.'));
    $('toggleSkills').hidden = skills.length <= 7;
    $('toggleSkills').textContent = showAllSkills ? 'Show fewer skills' : `Show all ${skills.length} skills`;
    $('toggleSkills').setAttribute('aria-expanded', String(showAllSkills));
  }
  function renderSalary() {
    const salary = currentBrief.metrics.salary;
    const container = $('salaryDetails'); container.replaceChildren();
    if (salary && validNumber(salary.median)) {
      container.append(node('p', 'salary-figure', money(salary.median, salary.currency)), node('p', 'salary-unit', `${salary.currency} per year · median advertised midpoint`));
      const range = node('div', 'salary-range');
      range.append(node('span', '', 'Middle 50%'), node('strong', '', `${money(salary.q1, salary.currency)} – ${money(salary.q3, salary.currency)}`));
      container.append(range);
      const coverage = currentBrief.metrics.relevant_postings ? Math.round(salary.postings / currentBrief.metrics.relevant_postings * 100) : 0;
      container.append(node('p', 'coverage-note', `Based on ${salary.postings} comparable salary postings (${coverage}% of the sample). ${salary.postings < 15 || coverage < 30 ? 'Limited evidence; validate before budgeting.' : 'Advertised ranges, not actual employee pay.'}`));
    } else {
      container.append(node('p', 'empty-state', 'No comparable salary data'), node('p', 'coverage-note', 'The retrieved postings do not provide enough compatible currency and pay-period information. No salary has been estimated.'));
    }
    $('outlookLabel').textContent = currentBrief.hiring_outlook.label || 'Not assessed';
    $('outlookReason').textContent = currentBrief.hiring_outlook.reason || '';
  }
  function renderRecommendations() {
    const rec = currentBrief.recommendations, container = $('recommendations'); container.replaceChildren();
    for (const [label,value] of [['Suggested job title',rec.job_title],['Salary guidance',rec.salary_band]]) {
      const group = node('div'); group.append(node('p','recommendation-label',label), node('p','recommendation-value', value || 'Insufficient evidence')); container.append(group);
    }
    const group = node('div','recommendation-skills'); group.append(node('p','recommendation-label','Skills to lead your job description with'));
    const tags = node('ul','skill-tags');
    for (const skill of rec.top_skills || []) tags.append(node('li','',skill));
    if (!tags.children.length) tags.append(node('li','','Insufficient evidence'));
    group.append(tags); container.append(group);
  }
  function renderInsights() {
    const filter = $('confidenceFilter').value;
    const items = currentBrief.insights.filter(i => filter === 'all' || i.confidence === filter);
    $('insights').replaceChildren();
    for (const insight of items) {
      const row = node('div','insight');
      const badge = node('span', `badge ${insight.confidence.toLowerCase()}`, insight.confidence);
      badge.setAttribute('aria-label', `${insight.confidence} confidence`);
      const content = node('div'); content.append(node('p','',insight.finding));
      if (insight.evidence_ids.length) {
        const link = node('button','text-button evidence-button', `Inspect ${insight.postings} supporting posting${insight.postings === 1 ? '' : 's'}`);
        link.type = 'button';
        link.addEventListener('click', () => {
          evidenceFilter = new Set(insight.evidence_ids); $('sourceSearch').value = '';
          $('sourcesPanel').open = true; renderSources(); $('sourcesPanel').scrollIntoView({block:'start'}); $('sourceSearch').focus({preventScroll:true});
        });
        content.append(link);
      } else content.append(node('p','small muted','No supporting postings in this sample.'));
      row.append(badge, content); $('insights').append(row);
    }
    if (!items.length) $('insights').append(node('p','empty-state','No findings at this confidence level.'));
  }
  function renderSources() {
    const query = $('sourceSearch').value.trim().toLocaleLowerCase();
    const sources = currentBrief.sources.filter(s => (!evidenceFilter || evidenceFilter.has(s.id)) && [s.title,s.employer,s.location,s.source].join(' ').toLocaleLowerCase().includes(query));
    $('sourceLinks').replaceChildren();
    for (const source of sources) {
      const row = node('li','source-item'); const url = safeUrl(source.url);
      const title = node(url ? 'a' : 'span','',source.title);
      if (url) { title.href = url; title.target = '_blank'; title.rel = 'noopener noreferrer'; }
      row.append(title, node('p','', `${source.employer || 'Employer not specified'} · ${source.source || 'Job source'}`), node('p','',source.location || 'Location not specified'));
      $('sourceLinks').append(row);
    }
    $('sourceCount').textContent = `${sources.length} of ${currentBrief.sources.length} original postings${evidenceFilter ? ' · filtered to this finding' : ''}`;
    $('sourceTotal').textContent = `${currentBrief.sources.length} source links`;
    $('clearEvidence').hidden = !evidenceFilter;
    if (!sources.length) $('sourceLinks').append(node('li','empty-state','No postings match this search. Try a different employer or job title.'));
  }
  function renderNotes() {
    const notes = currentBrief.run_notes; const container = $('runNotes'); container.replaceChildren();
    container.append(node('p','', `${notes.postings_analyzed ?? 'Unknown'} postings analyzed in ${notes.attempts ?? 'unknown'} search attempt(s).`));
    const list = node('ul'); for (const note of [...new Set(notes.assumptions || [])]) list.append(node('li','',note)); container.append(list);
    if (notes.conversation?.length) {
      container.append(node('h4','','Clarifications'));
      for (const turn of notes.conversation) {
        for (const question of turn.questions || []) container.append(node('p','', `${question.question} ${turn.answers?.[question.field] || 'No answer recorded'}`));
      }
    }
  }
  function asMarkdown(brief) {
    const lines = ['# Talent Market Brief','',brief.summary,'','## Insights',''];
    for (const i of brief.insights) lines.push(`- **${i.confidence}** (${i.postings} postings): ${i.finding}`);
    lines.push('','## Recommendations','',`- Title: ${brief.recommendations.job_title}`,`- Salary: ${brief.recommendations.salary_band}`,`- Skills: ${(brief.recommendations.top_skills || []).join(', ')}`,'',`## Hiring outlook: ${brief.hiring_outlook.label}`,'',brief.hiring_outlook.reason,'','## Run notes','');
    for (const note of brief.run_notes.assumptions || []) lines.push(`- ${note}`);
    for (const turn of brief.run_notes.conversation || []) lines.push(`- Clarification: ${JSON.stringify(turn)}`);
    lines.push('','## Sources','');
    for (const s of brief.sources) lines.push(`- ${s.title} — ${s.employer} (${s.source}): ${s.url}`);
    return lines.join('\n') + '\n';
  }
  function render(brief, markdown, remember = true) {
    if (!validBrief(brief)) throw Error('This file is not a valid market brief. Open a brief.json exported by Talent Market Scout.');
    currentBrief = brief; showAllSkills = false; evidenceFilter = null;
    const request = brief.run_notes.request || {}, metrics = brief.metrics;
    $('reportTitle').textContent = request.role || brief.recommendations.job_title || 'Market research';
    $('reportContext').textContent = [request.location, request.work_mode ? `${request.work_mode === 'any' ? 'Any' : request.work_mode[0].toUpperCase()+request.work_mode.slice(1)} roles` : null].filter(Boolean).join(' · ');
    $('reportSummary').textContent = brief.summary;
    $('requestHint').textContent = `${request.role || 'Saved brief'}${request.location ? ' in '+request.location : ''} — edit request`;
    for (const key of ['role','location','country','currency','work_mode']) if (request[key]) $('intake').elements.namedItem(key).value = request[key];
    $('metrics').replaceChildren();
    const total = metrics.relevant_postings, employerCount = new Set(brief.sources.map(s=>s.employer).filter(Boolean)).size;
    metric('Relevant postings', number(total), `${employerCount} employers in this sample`);
    metric('Median advertised pay', metrics.salary ? money(metrics.salary.median, metrics.salary.currency) : 'Not available', metrics.salary ? `${metrics.salary.currency} / year · ${metrics.salary.postings} comparable postings` : 'No compatible salary sample');
    metric('Disclose pay', validNumber(metrics.pay_disclosure_share) ? `${Math.round(metrics.pay_disclosure_share*total)} / ${total}` : 'Not available', validNumber(metrics.pay_disclosure_share) ? `${Math.round(metrics.pay_disclosure_share*100)}% of relevant postings` : 'No relevant sample');
    metric('Recent activity', number(metrics.published_or_updated_last_7_days ?? metrics.published_last_7_days ?? 0), 'Published or updated in 7 days');
    $('confidenceFilter').value = 'all'; $('sourceSearch').value = ''; $('sourcesPanel').open = false;
    renderSkills(); renderSalary(); renderRecommendations(); renderInsights(); renderSources(); renderNotes();
    const date = new Date(brief.run_notes.generated_at);
    $('reportDate').textContent = Number.isNaN(date.getTime()) ? 'Saved market research' : `Prepared ${date.toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'})}. Source listings may change.`;
    const md = typeof markdown === 'string' ? markdown : asMarkdown(brief);
    $('downloads').replaceChildren(); downloadUrls.splice(0).forEach(url=>URL.revokeObjectURL(url));
    for (const [name,content,type,label] of [['brief.json',JSON.stringify(brief,null,2),'application/json','Download JSON'],['brief.md',md,'text/markdown','Download Markdown']]) {
      const link = node('a','button secondary',label); link.download = name; link.href = URL.createObjectURL(new Blob([content],{type})); downloadUrls.push(link.href); $('downloads').append(link);
    }
    $('result').hidden = false; $('pause').hidden = true; $('requestPanel').open = false;
    if (remember) { try { sessionStorage.setItem(storageKey, JSON.stringify({brief,markdown:md})); } catch { /* Report still works if browser storage is unavailable. */ } }
  }
  function showPause(data) {
    runId = data.run_id; pauseKind = data.pause.kind; $('pause').hidden = false; $('questions').replaceChildren();
    $('requestPanel').open = false;
    $('pauseTitle').textContent = pauseKind === 'clarification' ? 'A little more detail' : 'Review the search plan';
    if (pauseKind === 'clarification') {
      for (const question of data.pause.questions) {
        const label = node('label','',question.question), input = node('input'); input.name = question.field; input.required = true; label.append(input); $('questions').append(label);
      }
    } else {
      for (const [key,labelText,value,type] of [['titles','Job title variants (separate with commas)',data.pause.plan.titles.join(', '),'text'],['location','Location',data.pause.plan.location,'text'],['days','Search window in days',data.pause.plan.days,'number'],['target','Target postings',data.pause.plan.target,'number']]) {
        const label = node('label','',labelText), input = node('input'); input.name = key; input.type = type; input.value = value; input.required = true;
        if (key === 'location') input.readOnly = true;
        if (type === 'number') { input.min = '1'; input.max = key === 'days' ? '90' : '300'; }
        label.append(input); $('questions').append(label);
      }
    }
    status('Paused for your input. Continue when you are ready.'); $('questions').querySelector('input')?.focus();
  }
  async function send(path, body) {
    const buttons = document.querySelectorAll('#intake button, #resume button'); buttons.forEach(b=>b.disabled=true);
    status('Researching real job postings. Larger samples can take several minutes.',false,true);
    try {
      const response = await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      const data = await response.json();
      if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Check the request values and try again.');
      runId = data.run_id;
      if (data.status === 'paused') showPause(data);
      else { render(data.brief,data.markdown); status('Research complete. Review the evidence and coverage below.'); $('result').scrollIntoView({block:'start'}); }
    } catch (error) { status(error.message || 'The request could not be completed. Try again.',true); }
    finally { buttons.forEach(b=>b.disabled=false); $('status').dataset.busy = 'false'; }
  }
  $('intake').addEventListener('submit', event => {
    event.preventDefault(); const form = new FormData(event.target), request = {};
    for (const key of ['role','location','country','currency','work_mode']) request[key] = form.get(key);
    $('pause').hidden = true; send('/api/runs',{request,provider:form.get('provider'),approve_plan:form.has('approve_plan')});
  });
  $('resume').addEventListener('submit', event => {
    event.preventDefault(); const form = new FormData(event.target);
    const answers = pauseKind === 'clarification' ? Object.fromEntries(form) : {titles:form.get('titles').split(',').map(v=>v.trim()).filter(Boolean),location:form.get('location'),days:Number(form.get('days')),target:Number(form.get('target'))};
    send(`/api/runs/${runId}/resume`,{answers});
  });
  $('importBrief').addEventListener('change', async event => {
    const file = event.target.files[0]; if (!file) return;
    try {
      if (file.size > 5*1024*1024) throw Error('Choose a brief JSON file smaller than 5 MB.');
      const brief = JSON.parse(await file.text()); render(brief); status('Opened your saved brief. No new research was run.'); $('result').scrollIntoView({block:'start'});
    } catch (error) { status(error instanceof SyntaxError ? 'This file is not valid JSON. Choose an exported brief.json.' : error.message,true); }
    finally { event.target.value = ''; }
  });
  $('toggleSkills').addEventListener('click',()=>{showAllSkills=!showAllSkills;renderSkills();});
  $('confidenceFilter').addEventListener('change',renderInsights);
  $('sourceSearch').addEventListener('input',renderSources);
  $('clearEvidence').addEventListener('click',()=>{evidenceFilter=null;renderSources();});
  $('printReport').addEventListener('click',()=>window.print());
  try { const saved=JSON.parse(sessionStorage.getItem(storageKey)); if(saved?.brief){render(saved.brief,saved.markdown,false);status('Restored the last completed brief in this tab.');} } catch { try { sessionStorage.removeItem(storageKey); } catch { /* Storage can be disabled. */ } }
})();
