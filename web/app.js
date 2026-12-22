'use strict';
const $=id=>document.getElementById(id);
const grades=['No DR','Mild','Moderate','Severe','Proliferative'];
const meaning=[
 'The model selected the no-DR class. This does not rule out diabetic retinopathy, other eye disease or findings outside the captured field.',
 'The model selected the mild DR class. This is below the prototype’s Grade 2+ referral cutoff; it is not an all-clear result.',
 'The model selected the moderate DR class. This falls within the prototype’s referable category, defined as Grades 2–4.',
 'The model selected the severe DR class. This falls within the prototype’s referable category, defined as Grades 2–4.',
 'The model selected the proliferative DR class. This falls within the prototype’s referable category. The label does not independently confirm new vessel growth.'
];
let evaluating=true, displayedGrade=null;
let file=null,originalUrl=null,busy=false,selection=0,reportReady=false,patientSnapshot=null;
function message(text,error=false){$('message').hidden=!text;$('message').textContent=text;$('message').classList.toggle('error',error)}
function canRun() {
  return file && !busy && (evaluating ? $('eval-consent').checked : patientSnapshot);
}

function setBusy(value) {
  busy = value;
  for (const id of ['file','remove','case-id','eye','edit-patient','new-patient',
                    'patient-mode','image-mode','reference','eval-consent']) {
    $(id).disabled = value;
  }
  $('run').disabled = !canRun();
  $('run').textContent = value ? 'Processing image…' : evaluating ? 'Evaluate image →' : 'Assess & screen →';
  $('report').setAttribute('aria-busy', String(value));
}

let isMatlab = false;
async function status() {
  try {
    const response = await fetch('/api/status');
    if (!response.ok) throw Error();
    const service = await response.json();
    isMatlab = service.runtime === 'MATLAB';
    $('status').textContent = (service.model && (!isMatlab || service.matlab)) ? 'Model ready' : 'Model unavailable';
  } catch {
    $('status').textContent = 'Service unavailable. Please retry shortly.';
  }
}
$('refresh-status').onclick=status;status();
function clearReport(){
 displayedGrade = null;
 $('rejection').hidden = true;
 $('rejection-reason').textContent = $('rejection-detail').textContent = '';
 $('comparison').hidden = true;
 $('comparison').textContent = $('report-size').textContent = '';
 $('evidence-grid').replaceChildren();
 $('lightbox-image').removeAttribute('src');
 for (const id of ['gradebadge','grade-title','grade-subtitle','referral','referral-detail','score','summary','interpretation','quality-feedback']) $(id).textContent='';
 reportReady=false;$('report').hidden=true;$('empty').hidden=false;$('print').disabled=true;$('notes').value='';$('reviewer-name').value='';$('disposition').selectedIndex=0;}
// Inspect the file itself before canvas conversion can flatten an animation.
async function checkFormat(blob) {
  const signature = new Uint8Array(await blob.slice(0, 8).arrayBuffer());
  if (signature[0] === 255 && signature[1] === 216 && signature[2] === 255) return;
  if (signature.join(',') !== '137,80,78,71,13,10,26,10') throw Error('Choose a PNG or JPEG file.');
  // The APNG animation control chunk must precede the first image data chunk.
  let offset = 8;
  while (offset + 12 <= blob.size) {
    const header = await blob.slice(offset, offset + 8).arrayBuffer();
    const type = String.fromCharCode(...new Uint8Array(header, 4));
    if (type === 'acTL') throw Error('Choose a single still photograph.');
    if (type === 'IDAT') return;
    offset += 12 + new DataView(header).getUint32(0);
  }
  throw Error('Could not read this PNG file.');
}

async function prepareImage(source, image) {
  const width = image.naturalWidth, height = image.naturalHeight;
  if (source.size <= 4 * 1024 * 1024 && width * height <= 25000000) {
    return {body: source, width, height};
  }
  const scale = Math.min(1, 1024 / Math.max(width, height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(width * scale));
  canvas.height = Math.max(1, Math.round(height * scale));
  const context = canvas.getContext('2d');
  if (!context) throw Error('Your browser could not prepare the image. Try a smaller copy.');
  context.imageSmoothingQuality = 'high';
  context.drawImage(image, 0, 0, canvas.width, canvas.height);
  const body = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
  if (!body) throw Error('Could not prepare the upload. Try a smaller copy.');
  return {body, width: canvas.width, height: canvas.height};
}

async function selectFile(chosen) {
  if (busy) return;
  const ticket = ++selection;
  if (patientSnapshot) setStep('image');
  clearReport();
  message('');
  if (file || !chosen) {
    $('reference').value = '';
    $('eval-consent').checked = false;
  }
  file = null;
  $('run').disabled = true;
  $('selected').hidden = true;
  $('preview').removeAttribute('src');
  $('image-sizing').hidden = !chosen;
  $('image-sizing').textContent = chosen ? 'Preparing image…' : '';
  if (originalUrl) URL.revokeObjectURL(originalUrl);
  originalUrl = null;
  if (!chosen) return;
  const url = URL.createObjectURL(chosen);
  try {
    await checkFormat(chosen);
    if (ticket !== selection) return;
    const photo = new Image();
    photo.src = url;
    await photo.decode();
    if (ticket !== selection) return;
    const prepared = await prepareImage(chosen, photo);
    if (ticket !== selection) return;
    file = prepared.body;
    originalUrl = url;
    $('preview').src = url;
    $('selected').hidden = false;
    $('filename').textContent = chosen.name;
    $('filemeta').textContent = `Original ${photo.naturalWidth} × ${photo.naturalHeight} px`;
    const transfer = chosen === file ? 'Original size retained' :
      `Upload copy ${prepared.width} × ${prepared.height} px`;
    $('image-sizing').textContent = transfer + (Math.min(prepared.width, prepared.height) < 224
      ? '. Enlarging to the model input cannot restore missing detail.' : '.');
    $('run').disabled = !canRun();
  } catch (err) {
    if (ticket !== selection) return;
    $('image-sizing').hidden = true;
    message(err.name === 'EncodingError' ? 'Cannot decode this image. Try another PNG or JPEG.' : err.message, true);
  } finally {
    if (originalUrl !== url) URL.revokeObjectURL(url);
  }
}

$('retry-image').onclick = () => { $('file').value = ''; $('file').click(); };
$('file').onchange=e=>selectFile(e.target.files[0]);
$('remove').onclick=()=>{$('file').value='';selectFile(null)};
$('dropzone').ondragover=e=>{e.preventDefault();if(!busy)$('dropzone').classList.add('drag')};
$('dropzone').ondragleave=()=>{$('dropzone').classList.remove('drag')};
$('dropzone').ondrop=e=>{e.preventDefault();$('dropzone').classList.remove('drag');if(!busy){$('file').value='';selectFile(e.dataTransfer.files[0])}};
function imageCard(title,src,description){const f=document.createElement('figure');let view;if(src){view=document.createElement('button');view.type='button';view.className='imagebutton';view.setAttribute('aria-label','Enlarge '+title);const i=document.createElement('img');i.src=src;i.alt=title;view.append(i);view.onclick=()=>{$('lightbox-title').textContent=title;$('lightbox-image').src=src;$('lightbox-image').alt=title;$('lightbox-caption').textContent=description;$('lightbox').showModal()}}else{view=document.createElement('div');view.className='unavailable';view.textContent='Not returned by the analysis'}const caption=document.createElement('figcaption'),strong=document.createElement('strong'),p=document.createElement('p');strong.textContent=title;p.textContent=description;caption.append(strong,p);f.append(view,caption);return f;}
function qualityMetric(value,id,format,detail){const valid=typeof value==='number'&&Number.isFinite(value);$(id+'-value').textContent=valid?format(value):'Unavailable';$(id+'-detail').textContent=valid?detail(value):'Not returned by the backend.'}
function render(d,meta){renderPatient();setStep('review');const q=d.quality||{};const hasGrade=Number.isInteger(d.grade)&&d.grade>=0&&d.grade<=4&&q.accepted===true;const rejected=q.accepted===false;const grade=hasGrade?d.grade:null;const hasScore=hasGrade&&typeof d.score==='number'&&Number.isFinite(d.score)&&d.score>=0&&d.score<=1;
 $('report-size').textContent = $('filemeta').textContent + ' · ' + $('image-sizing').textContent;
 $('report-ref').textContent = evaluating ? 'Image evaluation' : `Case: ${meta.caseRef}`;
 $('report-eye').textContent = evaluating ? '' : meta.eye;
 $('report-eye').hidden = evaluating;
 displayedGrade = grade;
 updateComparison();
 $('report-time').textContent=meta.time;
 $('gradebadge').textContent=hasGrade?String(grade):'—';$('grade-title').textContent=hasGrade?`Grade ${grade} · ${grades[grade]}`:rejected?'Recapture required':'No grade available';
 $('grade-subtitle').textContent=hasGrade?'Automated prediction · pending clinician assessment':rejected?'Image did not pass the automated quality gate.':'Quality review only. No severity result was issued.';
 $('referral').textContent=hasGrade?(grade>=2?'Referable range':'Below referral cutoff'):'Not assessed';$('referral-detail').textContent=hasGrade?'Prototype rule: predicted grade ≥ 2':'A valid grade is needed to apply the screening rule.';
 $('score').textContent=hasScore?`${(d.score*100).toFixed(1)}%`:'Not available';$('quality-status').textContent=q.accepted===true?'Checks passed':rejected?'Recapture':'Not available';
 $('summary').textContent=hasGrade?`The model classified the submitted image as Grade ${grade} (${grades[grade]}). ${hasScore?`The top-class score was ${(d.score*100).toFixed(1)}%. `:''}${grade>=2?'This meets the prototype’s Grade 2+ screening flag for clinician assessment.':'This falls below the prototype’s Grade 2+ screening flag; clinical review is still required.'}`:rejected?'The quality gate rejected this image, so a severity grade and referral category are not issued. Review the quality observations below before repeating the capture.':'No valid severity prediction was returned. Check that a trained model is available, and review any processing details below.';
 $('interpretation').textContent=hasGrade?meaning[grade]:'An image without a valid grade cannot be interpreted as a negative screening result.';
 $('review-focus').textContent=hasGrade?'Inspect the original image, confirm image adequacy, and compare the predicted grade with the observed findings. Record any disagreement and clinician-directed follow-up below.':'Check focus, illumination and positioning; confirm that the retina is visible. Obtain an adequate fundus image before repeating the screening.';
 $('quality-feedback').textContent=q.feedback||'No quality feedback was returned.';
 qualityMetric(q.focus,'focus',v=>v.toExponential(2),v=>v>0.00003?'Above the experimental focus cutoff.':'At or below the experimental focus cutoff.');
 qualityMetric(q.brightness,'brightness',v=>`${(v*100).toFixed(1)}%`,v=>v>0.08&&v<0.92?'Inside the experimental brightness range.':'Outside the experimental brightness range.');
 qualityMetric(q.coverage,'coverage',v=>`${(v*100).toFixed(1)}%`,v=>v>0.25?'Above the experimental coverage cutoff.':'At or below the experimental coverage cutoff.');
 $('evidence-grid').replaceChildren(
 imageCard('Original image',originalUrl,'The uploaded image, preserved for visual comparison. Review this alongside the processed views.'),
 imageCard('Enhanced input',validImage(d.enhanced),'Contrast-enhanced and resized input used for classification. Enhancement may change the appearance of details.'),
 imageCard('Grad-CAM attention',hasGrade?validImage(d.heatmap):null,'Warmer colours indicate areas contributing to the selected class. Attention is not a lesion boundary or confirmation of disease.'),
 imageCard('Vessel candidates',validImage(d.vessels),'Experimental vessel-like structures from image filtering. This may include noise and does not confirm abnormal vessels.')
 );
 $('backend-note').textContent=d.note||'No additional backend message.';updateReview();$('empty').hidden=true;$('report').hidden=false;$('print').disabled=false;reportReady=true;
}
function validImage(value){return typeof value==='string'&&value.startsWith('data:image/png;base64,')?value:null}
function updateReview(){$('review-status').textContent=$('disposition').selectedIndex===0?'Awaiting review':'Review entered';$('printed-review').textContent=`Reviewer: ${$('reviewer-name').value.trim()||'Not specified'}\nStatus: ${$('disposition').value}\n\n${$('notes').value.trim()||'No reviewer observations entered.'}`}
$('disposition').onchange=updateReview;$('notes').oninput=updateReview;$('reviewer-name').oninput=updateReview;
const checkNames = {
  field_of_view: 'framing', fundus_colour: 'retinal colour', colour_variation: 'colour variation', vessel_pattern: 'visible vessels',
  focus: 'focus', exposure: 'lighting', glare: 'glare', coverage: 'field coverage',
  matlab_quality: 'image quality'
};

$('run').onclick = async () => {
  if (!canRun()) return;
  const meta = {caseRef: $('case-id').value.trim(), eye: $('eye').value, time: new Date().toLocaleString()};
  clearReport();
  setStep('image');
  setBusy(true);
  message('Checking the fundus photograph before grading…');
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), isMatlab ? 310000 : 130000);
  try {
    const response = await fetch('/api/screen', {
      method: 'POST', headers: {'Content-Type': 'application/octet-stream'},
      body: file, signal: controller.signal
    });
    const result = await response.json().catch(() => null);
    if (!response.ok) throw Error(result?.error || 'Screening unavailable. Please retry.');
    const quality = result?.quality;
    if (quality?.gate_version !== 'fundus-v2' || !Array.isArray(quality.failed_checks)) {
      throw Error('Retinal image checks unavailable. No grade was issued. Please retry later.');
    }
    if (quality.accepted !== true || quality.failed_checks.length) {
      const checks = quality.failed_checks.map(key => checkNames[key]).filter(Boolean);
      const identity = ['field_of_view', 'fundus_colour', 'colour_variation', 'vessel_pattern'];
      const unverified = identity.some(key => quality.failed_checks.includes(key));
      $('empty').hidden = true;
      $('rejection-reason').textContent = unverified ? 'No retinal image detected' : 'Image quality too low';
      $('rejection-detail').textContent = unverified
        ? 'Choose a colour fundus photograph with the retinal field and vessels visible.'
        : 'Try a clearer, evenly lit fundus photograph.';
      if (checks.length) $('rejection-detail').textContent += ' Check ' + checks.join(', ') + '.';
      $('rejection').hidden = false;
      message('No grade was issued. Choose another image.', true);
      $('message').scrollIntoView({block: 'start'});
      return;
    }
    if (result.abstention_reason || !Number.isInteger(result.grade) || result.grade < 0 || result.grade > 4) {
      message(result.note || 'No grade was issued. This image needs manual review.', true);
      return;
    }
    render(result, meta);
    message('');
    if (window.matchMedia('(max-width: 800px)').matches) {
      document.querySelector('.reviewheading').scrollIntoView({block: 'start'});
    }
  } catch (error) {
    message(error.name === 'AbortError' ? 'The request timed out. No result is available.' : error.message, true);
  } finally {
    clearTimeout(timeout);
    setBusy(false);
  }
};
$('print').onclick=()=>{if(reportReady){updateReview();window.print()}};
window.addEventListener('beforeprint',updateReview);
$('close-lightbox').onclick=()=>$('lightbox').close();

// Patient information is session-only and is never sent to /api/screen.
function setStep(stage){for(const name of ['patient','image','review'])$('step-'+name).classList.toggle('active',name===stage)}
const localToday=new Date();$('last-exam').max=[localToday.getFullYear(),String(localToday.getMonth()+1).padStart(2,'0'),String(localToday.getDate()).padStart(2,'0')].join('-');
function patientData(){return {
 name:$('patient-name').value.trim(),reference:$('patient-ref').value.trim(),age:$('patient-age').value,
 gender:$('patient-gender').value,phone:$('patient-phone').value.trim(),eye:$('patient-eye').value,
 diabetes:$('diabetes-type').value,duration:$('diabetes-years').value,hypertension:$('hypertension').value,
 priorDR:$('prior-dr').value,lastExam:$('last-exam').value,treatment:$('previous-treatment').value,
 symptoms:$('symptoms').value,history:$('history-notes').value.trim(),consent:$('consent').checked
}}
$('patient-form').onsubmit=e=>{e.preventDefault();if(busy)return;if(!$('patient-form').reportValidity())return;const data=patientData();
 if(!data.name||!data.reference){$('intake-error').textContent='Enter a patient name or alias and a case reference.';return}
 if(data.duration!==''&&Number(data.duration)>Number(data.age)){$('intake-error').textContent='Years since diagnosis cannot exceed the patient age.';return}
 if(data.diabetes==='No known diabetes'&&data.duration!==''){$('intake-error').textContent='Clear years since diagnosis when no diabetes is known.';return}
 if(!data.consent){$('intake-error').textContent='Confirm consent or authorised demonstration use before continuing.';return}
 $('intake-error').textContent='';patientSnapshot=Object.freeze({...data});$('case-id').value=data.reference;$('eye').value=data.eye;
 $('patient-strip-name').textContent=data.name;$('patient-strip-details').textContent=`${data.reference} · ${data.age} years · ${data.eye} · ${data.diabetes}`;
 $('patient-initials').textContent=data.name.split(/\s+/).slice(0,2).map(v=>v[0]).join('').toUpperCase();
 $('intake').hidden=true;$('patient-strip').hidden=false;$('screening-layout').hidden=false;setStep('image');$('run').disabled=!file;
 $('patient-strip').scrollIntoView({behavior:'smooth',block:'start'});
};
$('edit-patient').onclick=()=>{if(busy)return;clearReport();message('');patientSnapshot=null;$('run').disabled=true;$('screening-layout').hidden=true;$('patient-strip').hidden=true;$('intake').hidden=false;setStep('patient');$('intake').scrollIntoView({behavior:'smooth',block:'start'})};
$('new-patient').onclick=()=>{if(!busy)$('new-patient-dialog').showModal()};
$('cancel-new').onclick=()=>$('new-patient-dialog').close();
$('confirm-new').onclick=()=>{if(busy)return;$('new-patient-dialog').close();patientSnapshot=null;$('patient-form').reset();$('file').value='';selectFile(null);$('patient-report-grid').replaceChildren();$('patient-report-notes').textContent='';$('case-id').value='';$('eye').selectedIndex=0;$('intake-error').textContent='';$('screening-layout').hidden=true;$('patient-strip').hidden=true;$('intake').hidden=false;setStep('patient');$('patient-name').focus()};
function renderPatient(){const d=patientSnapshot;if(evaluating||!d)return;const values=[
 ['Patient / alias',d.name],['Case reference',d.reference],['Age',d.age+' years'],['Gender',d.gender],['Contact',d.phone||'Not provided'],['Eye',d.eye],
 ['Diabetes status',d.diabetes],['Since diagnosis',d.duration!==''?d.duration+' years':'Unknown'],['High blood pressure',d.hypertension],
 ['Previous DR diagnosis',d.priorDR],['Last eye exam',d.lastExam||'Unknown'],['Previous treatment',d.treatment],['Visual symptoms',d.symptoms]
 ];$('patient-report-grid').replaceChildren();for(const [label,value]of values){const item=document.createElement('div'),dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=label;dd.textContent=value;item.append(dt,dd);$('patient-report-grid').append(item)}
 $('patient-report-notes').textContent=d.history?'Additional reported history: '+d.history:'No additional history entered.';
}

function switchMode(imageOnly) {
  if (busy) return;
  evaluating = imageOnly;
  $('consent').checked = false;
  patientSnapshot = null;
  $('patient-report-grid').replaceChildren();
  $('patient-report-notes').textContent = '';
  $('patient-strip').hidden = true;
  $('intake').hidden = imageOnly;
  $('screening-layout').hidden = !imageOnly;
  $('eval-options').hidden = !imageOnly;
  document.querySelector('.workflow').hidden = imageOnly;
  document.querySelector('.patientreport').hidden = imageOnly;
  $('page-title').textContent = imageOnly ? 'Retinal image evaluation' : 'Patient screening';
  $('intro').textContent = imageOnly
    ? 'Check image quality and compare a prediction with a known grade.'
    : 'Enter case details, upload a retinal image and review the report.';
  $('image-mode').setAttribute('aria-pressed', String(imageOnly));
  $('patient-mode').setAttribute('aria-pressed', String(!imageOnly));
  $('upload-number').textContent = imageOnly ? '01' : '02';
  $('review-step').textContent = imageOnly ? '02 / RESULTS' : '03 / SCREENING REVIEW';
  $('file').value = '';
  selectFile(null);
  setBusy(false);
  setStep(imageOnly ? 'image' : 'patient');
}

$('image-mode').onclick = () => { if (!evaluating) switchMode(true); };
$('patient-mode').onclick = () => { if (evaluating) switchMode(false); };
$('eval-consent').onchange = () => { $('run').disabled = !canRun(); };
function updateComparison() {
  const reference = $('reference').value;
  const show = evaluating && displayedGrade !== null && reference !== '';
  $('comparison').hidden = !show;
  $('comparison').textContent = show
    ? `Known grade ${reference} · Predicted grade ${displayedGrade} · ${Number(reference) === displayedGrade ? 'Match' : 'Different grades'}`
    : '';
}
$('reference').onchange = updateComparison;
switchMode(true);
