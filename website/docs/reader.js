(() => {
  const docs = new Set(['USER_GUIDE.zh-CN.md','MARKDOWN_SYNTAX_REFERENCE.zh-CN.md','QUICK_START.zh-CN.md']);
  const file = new URLSearchParams(location.search).get('file');
  const root = document.getElementById('content');
  const titleNode = document.getElementById('title');
  const esc = value => value.replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const slug = value => value.toLowerCase().trim().replace(/<[^>]*>/g,'').replace(/[\[\]`*_~]/g,'').replace(/[^\p{L}\p{N}\s_-]/gu,'').replace(/\s+/g,'-');
  const counts = new Map();
  const safeHref = value => !/^(?:[a-z][a-z0-9+.-]*:|\/\/)/i.test(value) || /^(?:https?:|mailto:)/i.test(value);
  function inline(value) {
    let out = esc(value).replace(/!\[([^\]]*)\]\(([^)]+)\)/g,(_,alt,url)=>safeHref(url)?`<img loading=\"lazy\" alt=\"${alt}\" src=\"${esc(url)}\" onerror=\"this.replaceWith(document.createTextNode(this.alt || this.src))\">`:alt);
    out = out.replace(/`([^`]+)`/g,'<code>$1</code>')
      .replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>')
      .replace(/\*([^*]+)\*/g,'<em>$1</em>')
      .replace(/~~([^~]+)~~/g,'<del>$1</del>')
      .replace(/\[([^\]]+)\]\(([^\s)]+)(?:\s+"[^"]*")?\)/g,(_,label,url) => {
        let dest=url;
        if (/\.md(?:#.*)?$/i.test(url)) {
          const [path,fragment='']=url.split('#');
          const base=decodeURIComponent(path.split('/').pop());
          if (docs.has(base)) dest=`read.html?file=${encodeURIComponent(base)}${fragment?'#'+encodeURIComponent(fragment):''}`;
        }
        return safeHref(dest)?`<a href="${esc(dest)}">${label}</a>`:label;
      })
      .replace(/!\[([^\]]*)\]\(([^)]+)\)/g,(_,alt,url)=>safeHref(url)?`<img loading="lazy" alt="${alt}" src="${esc(url)}">`:alt)
      .replace(/\$\$([^$]+)\$\$/g,'<span class="math">$$$1$$</span>')
      .replace(/\$([^$\n]+)\$/g,'<span class="math">$1</span>');
    return out;
  }
  function render(source) {
    const lines=source.replace(/\r/g,'').split('\n'), out=[]; let i=0;
    while(i<lines.length){const line=lines[i];if(!line.trim()){i++;continue;}
      const fence=line.match(/^```(.*)$/); if(fence){const code=[];i++;while(i<lines.length&&!/^```/.test(lines[i]))code.push(lines[i++]);i++;out.push(`<pre><code>${esc(code.join('\n'))}</code></pre>`);continue;}
      const sameMath=line.match(/^\s*\$\$(.*?)\$\$\s*$/);if(sameMath){out.push(`<div class="math math-block">${esc(sameMath[1])}</div>`);i++;continue;}if(/^\s*\$\$/.test(line)){const formula=[line.replace(/^\s*\$\$/,'')];i++;while(i<lines.length&&!/\$\$\s*$/.test(lines[i]))formula.push(lines[i++]);if(i<lines.length)formula.push(lines[i++].replace(/\$\$\s*$/,''));out.push(`<div class="math math-block">${esc(formula.join('\n'))}</div>`);continue;}
      const heading=line.match(/^(#{1,6})\s+(.+?)\s*#*$/);if(heading){const base=slug(heading[2]),n=counts.get(base)||0;counts.set(base,n+1);const id=n?`${base}-${n}`:base;const level=heading[1].length;out.push(`<h${level} id="${esc(id)}">${inline(heading[2])}</h${level}>`);i++;continue;}
      if(/^\s*>/.test(line)){const quote=[];while(i<lines.length&&/^\s*>/.test(lines[i]))quote.push(lines[i++].replace(/^\s*>\s?/,''));out.push(`<blockquote>${quote.map(x=>`<p>${inline(x)}</p>`).join('')}</blockquote>`);continue;}
      if(/^\s*[-*+]\s+/.test(line)||/^\s*\d+[.)]\s+/.test(line)){const ordered=/^\s*\d/.test(line),tag=ordered?'ol':'ul',items=[];while(i<lines.length&&(/^\s*[-*+]\s+/.test(lines[i])||/^\s*\d+[.)]\s+/.test(lines[i])))items.push(`<li>${inline(lines[i++].replace(/^\s*(?:[-*+]\s+|\d+[.)]\s+)/,''))}</li>`);out.push(`<${tag}>${items.join('')}</${tag}>`);continue;}
      if(line.includes('|')&&i+1<lines.length&&/^\s*\|?\s*:?-{3,}/.test(lines[i+1])){const cells=x=>x.trim().replace(/^\||\|$/g,'').split('|').map(c=>c.trim());const head=cells(line);i+=2;const rows=[];while(i<lines.length&&lines[i].includes('|'))rows.push(cells(lines[i++]));out.push(`<table><thead><tr>${head.map(c=>`<th>${inline(c)}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${head.map((_,j)=>`<td>${inline(r[j]||'')}</td>`).join('')}</tr>`).join('')}</tbody></table>`);continue;}
      const para=[line];i++;while(i<lines.length&&lines[i].trim()&&!/^(#{1,6})\s|^```|^\s*>|^\s*[-*+]\s+|^\s*\d+[.)]\s+/.test(lines[i]))para.push(lines[i++]);out.push(`<p>${para.map(inline).join('<br>')}</p>`);
    }return out.join('\n');
  }
  if(!docs.has(file)){root.textContent='Unknown document. Return to the documentation index.';root.classList.add('doc-error');return;}
  fetch(file).then(response=>{if(!response.ok)throw new Error(`HTTP ${response.status}`);return response.text();}).then(source=>{const title=source.match(/^#\s+(.+)$/m)?.[1]||file;document.title=`${title} - Weavien`;titleNode.textContent=title;root.innerHTML=render(source);if(location.hash)document.getElementById(decodeURIComponent(location.hash.slice(1)))?.scrollIntoView();}).catch(error=>{root.textContent=`Could not load document: ${error.message}. Use the Markdown source link on the index page.`;root.classList.add('doc-error');});
})();
