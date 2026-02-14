async function listDocuments() {
  const res = await fetch('/documents');
  const docs = await res.json();
  const ul = document.getElementById('docList');
  ul.innerHTML = '';
  docs.forEach(d => {
    const li = document.createElement('li');
    const a = document.createElement('a');
    a.href = '#';
    a.textContent = `${d.filename} (${d.uploaded_at})`;
    a.onclick = async (e) => { e.preventDefault(); await viewDocument(d.id); };
    li.appendChild(a);
    ul.appendChild(li);
  });
}

async function viewDocument(id) {
  const res = await fetch(`/documents/${id}`);
  if (!res.ok) {
    alert('Failed to load document');
    return;
  }
  const doc = await res.json();
  document.getElementById('docMeta').textContent = `${doc.filename} — uploaded ${new Date(doc.uploaded_at).toLocaleString()}`;
  const pages = document.getElementById('pages');
  pages.innerHTML = '';
  doc.pages.forEach(p => {
    const div = document.createElement('div');
    div.className = 'page';
    const h = document.createElement('h3');
    h.textContent = `Page ${p.page_number}`;
    const pre = document.createElement('pre');
    pre.textContent = p.text || '';
    div.appendChild(h);
    div.appendChild(pre);
    pages.appendChild(div);
  });
}

async function uploadFile() {
  const input = document.getElementById('fileInput');
  const file = input.files[0];
  if (!file) { alert('Select a PDF first'); return; }
  const form = new FormData();
  form.append('file', file);
  const status = document.getElementById('status');
  status.textContent = 'Uploading...';
  try {
    const res = await fetch('/upload-pdf', { method: 'POST', body: form });
    if (!res.ok) throw new Error('Upload failed');
    const data = await res.json();
    status.textContent = `Uploaded: document id ${data.document_id}, pages ${data.pages}`;
    await listDocuments();
    await viewDocument(data.document_id);
  } catch (err) {
    status.textContent = `Error: ${err.message}`;
  }
}

document.getElementById('uploadBtn').addEventListener('click', uploadFile);
window.addEventListener('load', listDocuments);
