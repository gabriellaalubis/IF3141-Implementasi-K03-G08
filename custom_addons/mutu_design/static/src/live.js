'use strict';
const $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const labels={admin:'Admin',customer:'Pelanggan',designer:'3D Designer',manager:'3D Manager',ceo:'CEO',cfo:'CFO',portal_owner:'Penanggung Jawab Portal'};
const menus={orders:['▤','Pesanan'],board:['▥','Papan Pekerjaan'],revision:['◴','Revisi'],external:['↗','Komunikasi Eksternal'],notifications:['♧','Notifikasi'],accounts:['♙','Akun dan Hak Akses'],reports:['▥','Laporan']};
let boot, page, detail, tab='brief', currentVersion, handler, busy=false;
const has=(...roles)=>roles.some(r=>boot.roles.includes(r));

const MAX_FILE_SIZE = 100 * 1024 * 1024;

async function api(op, data = {}, files = {}) {
    const form = new FormData();

    form.append('csrf_token', $('meta[name=csrf]').content);
    form.append('payload', JSON.stringify({ op, ...data }));

    // Validasi berkas sebelum dikirim ke server.
    for (const [key, file] of Object.entries(files)) {
        if (!file || !file.name) continue;

        if (file.size === 0) {
            throw new Error(
                `Berkas "${file.name}" kosong.`
            );
        }

        if (file.size > MAX_FILE_SIZE) {
            throw new Error(
                `Ukuran berkas "${file.name}" melebihi batas maksimum 100 MB.`
            );
        }

        form.append(key, file);
    }

    let res;

    // Penanganan gangguan koneksi.
    try {
        res = await fetch('/mutu/api', {
            method: 'POST',
            body: form,
            credentials: 'same-origin'
        });
    } catch {
        throw new Error(
            'Tidak dapat terhubung ke server. Periksa koneksi dan coba kembali.'
        );
    }

    // Penanganan request terlalu besar.
    if (res.status === 413) {
        throw new Error(
            'Ukuran total unggahan melebihi batas yang dapat diterima server.'
        );
    }

    // Penanganan sesi kedaluwarsa.
    if (res.redirected || res.status === 401) {
        location.href = '/mutu/login';
        throw new Error('Sesi berakhir. Silakan masuk kembali.');
    }

    // Penanganan respons backend.
    let j;

    try {
        j = await res.json();
    } catch {
        if (res.status === 403) {
            throw new Error(
                'Akses ditolak atau token keamanan tidak valid.'
            );
        }

        if (res.status >= 500) {
            throw new Error(
                'Terjadi kesalahan internal server. Silakan coba kembali.'
            );
        }

        throw new Error(
            `Respons server tidak valid (HTTP ${res.status}).`
        );
    }

    if (!res.ok || j.error) {
        throw new Error(j.error || 'Permintaan gagal.');
    }

    return j.result;
}

const btn=(t,a,cls='primary')=>`<button class="${cls}" type="button" data-action="${a}">${esc(t)}</button>`;
const field=(t,n,v='',type='text',required=true)=>`<label class="field">${esc(t)}<input name="${n}" type="${type}" value="${esc(v)}" ${required?'required':''}></label>`;
const area=(t,n,v='')=>`<label class="field">${esc(t)}<textarea name="${n}" required>${esc(v)}</textarea></label>`;
const select=(t,n,opts,v='')=>`<label class="field">${esc(t)}<select name="${n}">${opts.map(([k,l])=>`<option value="${esc(k)}" ${String(k)===String(v)?'selected':''}>${esc(l)}</option>`).join('')}</select></label>`;
const title=(t,d='',a='')=>`<div class="row between"><div><h1>${esc(t)}</h1><p>${esc(d)}</p></div>${a}</div>`;
const badge=t=>`<span class="badge ${/Lengkap|Disetujui|Aktif/.test(t)&&!/Belum/.test(t)?'ok':''}">● ${esc(t)}</span>`;
const stats=p=>`<div class="stats">${p.map(([n,l])=>`<div class="stat"><strong>${esc(n)}</strong><small>${esc(l)}</small></div>`).join('')}</div>`;
const table=(heads,rows)=>`<div class="tablewrap"><table><thead><tr>${heads.map(h=>`<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(c=>`<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
const visibleMenus=()=>Object.keys(menus).filter(k=>({orders:has('admin','customer','designer','manager'),board:has('admin','designer','manager'),revision:has('admin','designer','manager'),external:has('admin'),notifications:true,accounts:has('admin','portal_owner'),reports:has('ceo','cfo')})[k]);
async function refresh(){boot=await api('bootstrap');if(detail)detail=await api('detail',{id:detail.id});}
function nav(){document.documentElement.style.setProperty('--accent',/^#[0-9A-Fa-f]{6}$/.test(boot.accent||'')?boot.accent:'#a65b43'); $('#identity').innerHTML=`<strong>${esc(boot.name)}</strong><br><small>${boot.roles.map(r=>esc(labels[r])).join(' · ')}</small>`;$('#nav').innerHTML=visibleMenus().map(k=>`<button data-nav="${k}" class="${page===k||page==='detail'&&k==='orders'?'active':''}"><i>${menus[k][0]}</i>${esc(k==='orders'&&has('customer')&&!has('admin','manager','designer')?'Pesanan Saya':menus[k][1])}${k==='notifications'?' · '+boot.notifications.filter(n=>!n.read).length:''}</button>`).join('');$('#crumb').textContent='MUTU / '+(page==='detail'?detail.code:menus[page]?.[1]||'');}
function ordersRows(list){return table(['Pesanan / Produk','Pelanggan','Brief','Pekerjaan','Desainer','Tenggat pelanggan',''],list.map(o=>[`<button class="link" data-order="${o.id}">${esc(o.code)}</button><br>${esc(o.product)}`,esc(o.customer)+'<br>'+esc(o.kind),badge(o.brief),badge(o.status),esc(o.designer),esc(o.due),`<button data-order="${o.id}">Buka</button>`]));}
async function render(){nav();const m=$('#main');if(page==='orders'){const list=boot.orders;m.innerHTML=title('Pesanan','Kelola brief, pantau desain, dan simpan setiap keputusan dalam satu alur.',has('admin')?btn('+ Pesanan','create_order'):'')+stats([[list.length,'Pesanan terdaftar'],[list.filter(o=>o.brief!=='Lengkap').length,'Brief perlu ditindaklanjuti'],[list.filter(o=>o.state==='review').length,'Menunggu tinjauan'],[list.filter(o=>o.state==='approved').length,'Desain disetujui']])+`<div class="row between"><h2>Daftar Pesanan</h2><div><a href="/mutu/export?format=csv">Ekspor CSV</a> · <a href="/mutu/export?format=xlsx">XLSX</a></div></div><div class="row"><input class="search" id="search" placeholder="Cari kode, produk, atau pelanggan…"><select id="statusfilter"><option value="">Semua status</option>${[...new Set(list.map(o=>o.status))].map(s=>`<option>${esc(s)}</option>`).join('')}</select></div><div id="rows">${ordersRows(list)}</div>`;return;}
if(page==='detail'){m.innerHTML=detailPage();return;}
if(page==='board'){const cols=[['brief','Menunggu Brief'],['queue','Menunggu Penugasan'],['work','Desain Dikerjakan'],['review','Menunggu Tinjauan'],['revision','Revisi Diminta'],['pending','Persetujuan Tambahan'],['approved','Desain Disetujui']];m.innerHTML=title('Papan Pekerjaan Desain','Pantau pembagian tugas, prioritas, dan status pekerjaan.')+`<div class="row"><label for="boardfilter">Desainer</label><select id="boardfilter"><option value="">Semua desainer</option>${[...new Set(boot.orders.map(o=>o.designer))].map(n=>`<option>${esc(n)}</option>`).join('')}</select></div><div class="kanban" style="grid-template-columns:repeat(7,minmax(185px,1fr))">${cols.map(([key,l])=>`<section class="column"><h3>${l}</h3>${boot.orders.filter(o=>o.state===key).sort((a,b)=>['high','normal','low'].indexOf(a.priority)-['high','normal','low'].indexOf(b.priority)).map(o=>`<article class="task" data-designer="${esc(o.designer)}"><button class="link" data-order="${o.id}">${esc(o.code)}</button><h3>${esc(o.product)}</h3><p>${esc(o.designer)} · ${esc(o.priority)}</p><small>Target ${esc(o.target)}</small></article>`).join('')}</section>`).join('')}</div>`;return;}
if(page==='revision'){m.innerHTML=title('Revisi','Pantau ketentuan dan riwayat revisi desain.')+table(['Pesanan','Batas','Terpakai','Sisa','Status'],boot.orders.map(o=>[`<button class="link" data-order="${o.id}" data-tabopen="rounds">${esc(o.code)}</button>`,o.limit,o.used,Math.max(0,o.limit-o.used),badge(o.status)]));return;}
if(page==='external'){const rows=await api('communications');m.innerHTML=title('Pencatatan Masukan dari Luar Portal','Catat pesan WhatsApp atau media sosial secara manual.',btn('+ Catat masukan','external_choose'))+table(['Pesanan','Kanal','Jenis','Versi','Isi','Dicatat oleh','Waktu'],rows.map(c=>[c.order,c.channel,c.kind,c.version?'V'+c.version:'—',c.text,c.author,c.date].map(esc)));return;}
if(page==='notifications'){m.innerHTML=title('Notifikasi','Pemberitahuan aktivitas desain.',btn('Tandai semua dibaca','read_notifications',''))+boot.notifications.map(n=>`<div class="notification row between"><b>${n.read?'':'● '}${esc(n.text)}</b>${boot.orders.some(o=>o.id===n.order)?`<button class="link" data-order="${n.order}">Lihat pesanan</button>`:''}</div>`).join('');return;}
if(page==='accounts'){const rows=await api('accounts'); const logs=has('portal_owner')?await api('account_logs'):[];m.innerHTML=title('Akun dan Hak Akses','Pengelolaan identitas, peran dan kewenangan.',(has('admin')?btn('Undang pelanggan','invite_choose'):'')+(has('portal_owner')?btn('+ Akun internal','internal',''):'')+btn('Konfigurasi','settings',''))+table(['Nama','Email','Peran','Status',''],rows.map(u=>[esc(u.name),esc(u.login),esc(u.roles.map(r=>labels[r]).join(', ')),badge(({active:'Aktif',pending:'Menunggu Aktivasi',revoked:'Akses dicabut'})[u.state]),has('portal_owner')?`<button data-user="${u.id}">Kelola akses</button>`:'']))+(has('portal_owner')?'<h2>Riwayat perubahan akun</h2>'+table(['Aktivitas','Pelaksana','Waktu','Sebelum','Sesudah'],logs.map(a=>[a.action,a.actor,a.date,a.before,a.after].map(esc))):'');return;}
if(page==='reports'){const today=new Date().toISOString().slice(0,10);m.innerHTML=title('Laporan','Pilih rentang periode pelaporan.')+`<form id="report-form" class="row">${select('Jenis','role',boot.roles.filter(r=>['ceo','cfo'].includes(r)).map(r=>[r,labels[r]]))}${field('Mulai','start',today.slice(0,7)+'-01','date')}${field('Sampai','end',today,'date')}<button class="primary">Tampilkan</button></form><div id="reportbody"></div>`;return;}}
function detailPage(){const o=detail;return `<button data-nav="orders" class="link">← Daftar pesanan</button>`+title(o.code+' · '+o.product,o.customer+' · '+o.kind,badge(o.status)+`<p><a href="/mutu?order=${o.id}">Tautan pesanan</a></p>`)+`<div class="tabs">${[['brief','Brief & detail'],['version','Versi & pratinjau'],['rounds','Putaran revisi'],['history','Riwayat aktivitas']].map(([k,l])=>`<button data-tab="${k}" class="${tab===k?'active':''}">${l}</button>`).join('')}</div>`+({brief:briefView,version:versionView,rounds:roundView,history:historyView}[tab])();}
function briefView(){const o=detail;return `<div class="split"><section><h2>Brief dan detail pesanan</h2>${badge(o.brief)}<p>${esc(o.note)}</p><div class="fields"><div><small>Kontak pelanggan</small><p>${esc(o.customer_email)} · ${esc(o.customer_phone)}</p></div><div><small>Deskripsi produk</small><p>${esc(o.description)}</p></div><div><small>Dimensi</small><p>${esc(o.dimensions)}</p></div><div><small>Jenis produk</small><p>${esc(o.product_type)}</p></div><div><small>Jumlah</small><p>${o.quantity}</p></div><div><small>Tenggat</small><p>${esc(o.due)}</p></div></div><h3>Referensi</h3>${o.references.map(r=>`<p><a href="${esc(r.url)}">${esc(r.name)}</a></p>`).join('')}${has('customer')&&['Belum Diajukan','Brief Belum Lengkap','Diajukan'].includes(o.brief)?btn('Ajukan / perbarui brief','brief'):''}${has('admin')&&o.brief==='Diajukan'?btn('Periksa kelengkapan','check'):''}</section><section><h2>Ketentuan revisi</h2><p>Batas ${o.limit} putaran · ${o.terms?'Disepakati':'Belum disepakati'}</p>${o.ownership_terms?`<p>${esc(o.ownership_terms)}</p>`:''}${has('customer','admin')&&!o.terms?btn(has('customer')?'Sepakati ketentuan':'Catat kesepakatan','terms'):''}<h2>Penugasan</h2><p>${esc(o.designer)} · ${esc(o.target)}</p><small>Pembaruan status: ${esc(o.status_at)}</small>${has('manager')&&o.brief==='Lengkap'&&o.terms&&['queue','work','revision','review','pending'].includes(o.state)?btn('Atur penugasan','assign'):''}${has('designer')&&o.designer_id&&['queue','work','revision','review'].includes(o.state)?btn('Perbarui status','status'):''}</section></div>`;}
function versionView(){const o=detail,v=o.versions.find(v=>v.id===currentVersion)||o.versions.at(-1);currentVersion=v?.id;return `<div class="row between"><h2>Versi dan pratinjau desain</h2>${has('designer')&&['work','revision'].includes(o.state)?btn('Unggah versi baru','upload'):''}</div>`+(v?`<div class="split"><section><select id="versionselect">${o.versions.map(x=>`<option value="${x.id}" ${x.id===v.id?'selected':''}>V${x.number} · ${esc(x.name)}</option>`).join('')}</select><p>${esc(v.note)}</p><p><small>Diunggah oleh ${esc(v.designer)} · ${esc(v.uploaded)} UTC</small></p>${v.preview?`${v.preview_type==='pdf'?`<iframe title="Pratinjau PDF" sandbox src="${esc(v.image_url)}" style="width:100%;height:440px;border:0"></iframe>`:`<img class="previewimg" style="max-height:440px" src="${esc(v.image_url)}" alt="Pratinjau desain" onerror="this.hidden=true">`}<p><a href="${esc(v.preview_url)}">Unduh pratinjau</a></p>`:''}<p><a href="${esc(v.file_url)}">Unduh berkas desain</a></p><p>${v.approved?'Disetujui oleh '+esc(v.approved_by)+' · '+esc(v.approved):''}</p></section><section><h2>Masukan desain</h2>${v.feedback.map(f=>`<div class="listitem"><b>${esc(f.author)} · ${esc(f.source)}</b><p>${esc(f.text)}</p><small>${esc(f.kind)}</small></div>`).join('')}${has('customer')&&o.state!=='approved'?btn('Kirim masukan','feedback'):''}${has('customer')&&o.state==='review'&&v.id===o.versions.at(-1).id?btn('Setujui versi desain','approve'):''}</section></div>`:'<p>Belum ada versi desain.</p>');}
function roundView(){const o=detail;return title('Rekap dan pengelolaan revisi')+stats([[o.limit,'Batas revisi'],[o.used,'Terpakai'],[Math.max(0,o.limit-o.used),'Sisa']])+((o.used>=o.limit||o.state==='pending')?'<div class="note">Batas revisi tercapai atau memerlukan persetujuan tambahan.</div>':'')+table(['Versi','Status','Keputusan'],o.rounds.map(r=>['V'+r.number,esc(({active:'Aktif',done:'Selesai',pending:'Menunggu Persetujuan Tambahan',denied:'Ditolak'})[r.state]),esc(r.decision)]))+(has('admin')&&o.state==='pending'?btn('Catat keputusan CEO','decision'):'');}
function historyView(){return (detail.communications?.length?'<h2>Komunikasi eksternal</h2>'+table(['Kanal','Versi','Isi','Dicatat oleh','Waktu'],detail.communications.map(c=>[esc(c.channel),esc(c.version||'—'),esc(c.text),esc(c.author),esc(c.date)])):'')+'<h2>Riwayat aktivitas</h2>'+detail.history.map(h=>`<div class="listitem"><b>${esc(h.action)}</b><p>${esc(h.actor)} · ${esc(h.date)} · ${esc(h.after)}</p></div>`).join('');}
function modal(t,html,h){handler=h;$('#modaltitle').textContent=t;$('#modalcontent').innerHTML=html;$('#modalerror').textContent='';$('#dialog').showModal();}
const optionsOrders=()=>boot.orders.map(o=>[o.id,o.code+' · '+o.product]);
function act(a){const o=detail;const mutate=(op,extra={})=>async(d,f)=>api(op,{id:o?.id,...d,...extra},f);const actions={preferences:()=>modal('Preferensi tampilan',field('Warna aksen','accent',boot.accent||'#a65b43','color'),d=>api('preferences',d)),settings:()=>modal('Konfigurasi portal',field('Batas revisi default','default_limit',boot.default_limit??2,'number')+field('Panduan pengisian brief','brief_hint',boot.brief_hint||'','text',false)+field('Awalan notifikasi','notification_prefix',boot.notification_prefix||'','text',false),d=>api('settings',d)),create_order:()=>modal('Daftarkan pesanan',field('Kode pesanan','code')+field('Produk','product')+field('Nama pelanggan','customer')+field('Email pelanggan','email','','email')+field('Kontak pelanggan','phone','','tel',false)+select('Jenis pelanggan','kind',[['B2B','B2B'],['B2C','B2C']])+field('Batas revisi','limit',boot.default_limit??2,'number')+area('Bukti persetujuan pemrosesan data (pendaftaran pertama)','privacy_evidence','')+field('Ketentuan kepemilikan / penggunaan desain (wajib B2B)','ownership_terms','','text',false),mutate(a)),brief:()=>modal('Ajukan brief',(boot.brief_hint?`<p>${esc(boot.brief_hint)}</p>`:'')+area('Deskripsi','description',o.description)+field('Dimensi','dimensions',o.dimensions)+field('Jenis produk','product_type',o.product_type)+field('Jumlah','quantity',o.quantity,'number')+field('Tenggat','due',o.due,'date')+field('Referensi','file','','file',false),mutate(a)),terms:()=>modal('Sepakati ketentuan revisi?',`<p>Batas ${o.limit} putaran. Masukan perbaikan untuk versi yang sama dihitung satu putaran hingga hasil revisi diunggah.</p>`+(has('admin')?area('Bukti kesepakatan pelanggan','evidence'):''),mutate(a)),check:()=>modal('Pemeriksaan brief',select('Hasil','result',[['complete','Lengkap'],['incomplete','Brief Belum Lengkap']])+area('Catatan','note'),mutate(a)),assign:()=>modal('Atur penugasan dan prioritas',select('Desainer','designer',boot.designers.map(u=>[u.id,u.name]),o.designer_id)+select('Prioritas','priority',[['normal','Normal'],['high','Tinggi'],['low','Rendah']],o.priority)+field('Target','target',o.target,'date'),mutate(a)),status:()=>modal('Perbarui status pekerjaan',select('Status','state',o.state==='review'?[['review','Menunggu Tinjauan Pelanggan']]:[['work','Desain Dikerjakan']]),mutate(a)),upload:()=>modal('Unggah versi desain baru',field('Berkas desain','file','','file')+field('Pratinjau JPG/PNG/PDF (opsional untuk berkas gambar/PDF)','preview','','file',false)+area('Keterangan perubahan','note'),mutate(a)),feedback:()=>modal('Kirim masukan',select('Jenis','kind',[['comment','Komentar biasa'],['revision','Permintaan revisi']])+area('Masukan','text'),mutate(a,{version:currentVersion})),approve:()=>{const v=o.versions.find(x=>x.id===currentVersion);if(!v)throw new Error('Versi desain tidak ditemukan.');modal('Setujui desain final?',`<p>Versi yang akan disetujui: <strong>V${esc(v.number)} · ${esc(v.name)}</strong></p><p>Persetujuan dicatat secara permanen pada versi terpilih.</p>`,mutate(a,{version:v.id}))},decision:()=>modal('Catat keputusan CEO',select('Keputusan','decision',[['accept','Disetujui'],['deny','Ditolak']])+field('Putaran tambahan jika disetujui','extra',1,'number')+area('Referensi keputusan CEO','reason'),mutate(a)),external_choose:()=>modal('Pilih pesanan',select('Pesanan','id',optionsOrders()),async d=>{const v=await api('detail',{id:d.id});return {next:()=>modal('Catat masukan eksternal',select('Kanal','channel',[['WhatsApp','WhatsApp'],['Media sosial','Media sosial'],['Lainnya','Lainnya']])+select('Jenis','kind',[['brief','Informasi kebutuhan'],['comment','Komentar biasa'],['revision','Permintaan revisi']])+select('Versi terkait','version',[['','Tanpa versi'],...v.versions.map(x=>[x.id,'V'+x.number])])+field('Waktu penerimaan','received',new Date(Date.now()+7*3600000).toISOString().slice(0,16),'datetime-local')+area('Isi masukan','text'),x=>api('external',{...x,id:d.id}))}}),invite_choose:()=>modal('Undang pelanggan',select('Pesanan terdaftar','id',optionsOrders()),d=>api('invite',d)),internal:()=>modal('Buat akun internal',field('Nama','name')+field('Email','email','','email')+select('Peran','role',Object.entries(labels).filter(([r])=>r!=='customer'))+field('Kata sandi sementara','password','','password')+area('Penugasan dan persetujuan','approval'),d=>api('internal',d)),read_notifications:async()=>{await api(a);await refresh();await render();}};if(actions[a])return actions[a]();}
async function openOrder(id,t='brief'){detail=await api('detail',{id});tab=t;currentVersion=detail.versions.at(-1)?.id;page='detail';await render();}
function reportRows(r){return stats(Object.entries(r.metrics).map(([k,v])=>[v,k]))+table(['Indikator / desainer','Jumlah','Persentase'],r.rows.map(x=>[esc(x.label),esc(x.value),x.share===undefined?'—':esc(x.share)+'%']));}
function showError(e){alert(e.message||String(e));}
document.addEventListener('click',async e=>{const b=e.target.closest('button');if(!b||busy)return;try{if(b.dataset.nav){page=b.dataset.nav;detail=null;await refresh();await render()}else if(b.dataset.order)await openOrder(b.dataset.order,b.dataset.tabopen);else if(b.dataset.tab){tab=b.dataset.tab;await render()}else if(b.dataset.action==='refresh'){await refresh();await render()}else if(b.dataset.action)await act(b.dataset.action);else if(b.dataset.user)modal('Kelola hak akses',select('Tindakan','action',[['grant','Berikan'],['change','Ubah'],['revoke','Cabut']])+select('Peran','role',Object.entries(labels))+area('Persetujuan pihak berwenang','approval'),d=>api('access',{...d,user:b.dataset.user}));}catch(e){showError(e)}});
$('#closemodal').onclick=()=>$('#dialog').close();$('#modalform').onsubmit=async e=>{e.preventDefault();if(busy)return;busy=true;const b=e.target.querySelector('button[type=submit]');b.disabled=true;try{const data={},files={};for(const [k,v] of new FormData(e.target))if(v instanceof File)files[k]=v;else data[k]=v;const result=await handler(data,files);$('#dialog').close();if(result?.next){result.next();return}if(result?.url)prompt('Undangan aktivasi (bagikan secara privat jika SMTP belum tersedia):',result.url);await refresh();await render()}catch(e){$('#modalerror').textContent=e.message}finally{busy=false;b.disabled=false;}};
document.addEventListener('submit',async e=>{if(e.target.id!=='report-form')return;e.preventDefault();try{$('#reportbody').innerHTML=reportRows(await api('report',Object.fromEntries(new FormData(e.target))))}catch(e){showError(e)}});
function filterOrders(){const q=$('#search').value.toLowerCase(),s=$('#statusfilter').value;$('#rows').innerHTML=ordersRows(boot.orders.filter(o=>(!s||s===o.status)&&[o.code,o.product,o.customer].join(' ').toLowerCase().includes(q)));}
document.addEventListener('input',e=>{if(e.target.id==='search')filterOrders()});document.addEventListener('change',e=>{if(e.target.id==='statusfilter')filterOrders();if(e.target.id==='boardfilter')document.querySelectorAll('.task').forEach(t=>t.hidden=!!e.target.value&&t.dataset.designer!==e.target.value);if(e.target.id==='versionselect'){currentVersion=Number(e.target.value);render().catch(showError)}});
(async()=>{try{await refresh();page=has('admin','customer','designer','manager')?'orders':has('portal_owner')?'accounts':has('ceo','cfo')?'reports':visibleMenus()[0];const id=new URL(location.href).searchParams.get('order');if(id&&visibleMenus().includes('orders'))await openOrder(id);else await render()}catch(e){$('#main').textContent=e.message}})();

setInterval(async()=>{if(!boot||busy||document.hidden||$('#dialog').open||['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName)||!['orders','detail','board','revision','notifications'].includes(page))return;const snapshotPage=page,snapshotId=detail?.id;try{const response=await fetch('/mutu/poll'+(snapshotId?'?id='+snapshotId:''),{credentials:'same-origin',cache:'no-store'});if(response.redirected||response.status===401){location.href='/mutu/login';return}if(!response.ok)return;const j=await response.json();if(snapshotPage!==page||snapshotId!==detail?.id||busy||$('#dialog').open)return;const old=JSON.stringify([boot.orders,boot.notifications,detail?.state,detail?.versions?.map(v=>[v.id,v.feedback.length]),detail?.rounds,detail?.brief]);boot=j.result;if(j.detail)detail=j.detail;const next=JSON.stringify([boot.orders,boot.notifications,detail?.state,detail?.versions?.map(v=>[v.id,v.feedback.length]),detail?.rounds,detail?.brief]);if(old!==next)await render();}catch(e){/* network failure is retried on next poll */}},15000);