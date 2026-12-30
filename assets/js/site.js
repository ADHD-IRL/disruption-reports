(function () {
  var root = document.documentElement;

  // Light and dark
  var themeBtn = document.querySelector('.theme-toggle');
  if (themeBtn) {
    themeBtn.addEventListener('click', function () {
      var current = root.getAttribute('data-theme') ||
        (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
      var next = current === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem('theme', next); } catch (e) {}
    });
  }


  // Floating back to top button on day pages
  var toTop = document.querySelector('.to-top');
  if (toTop) {
    var onScroll = function () { toTop.hidden = window.scrollY < 700; };
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
    toTop.addEventListener('click', function (e) {
      e.preventDefault();
      window.scrollTo({ top: 0, behavior: 'smooth' });
      var h = document.querySelector('.art-hed');
      if (h) { h.setAttribute('tabindex', '-1'); h.focus({ preventScroll: true }); }
    });
  }

  // Plain-English definitions: tap or focus a dotted term to read it
  var terms = document.querySelectorAll('dfn.term');
  if (terms.length) {
    var pop = document.createElement('div');
    pop.className = 'term-pop';
    pop.setAttribute('role', 'tooltip');
    pop.id = 'term-pop';
    pop.hidden = true;
    document.body.appendChild(pop);
    var openFor = null;
    var hide = function () { pop.hidden = true; if (openFor) openFor.removeAttribute('aria-describedby'); openFor = null; };
    var show = function (t) {
      if (openFor === t) { hide(); return; }
      pop.innerHTML = '';
      var b = document.createElement('b'); b.textContent = t.textContent;
      pop.appendChild(b);
      pop.appendChild(document.createTextNode(' ' + t.getAttribute('data-def')));
      pop.hidden = false;
      var r = t.getBoundingClientRect();
      var w = Math.min(320, document.documentElement.clientWidth - 24);
      pop.style.width = w + 'px';
      var left = Math.max(12, Math.min(r.left + window.scrollX, window.scrollX + document.documentElement.clientWidth - w - 12));
      pop.style.left = left + 'px';
      pop.style.top = (r.bottom + window.scrollY + 8) + 'px';
      t.setAttribute('aria-describedby', 'term-pop');
      openFor = t;
    };
    terms.forEach(function (t) {
      t.setAttribute('role', 'button');
      t.addEventListener('click', function (e) { e.stopPropagation(); show(t); });
      t.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); show(t); }
        if (e.key === 'Escape') hide();
      });
    });
    document.addEventListener('click', function (e) { if (!pop.contains(e.target)) hide(); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') hide(); });
    window.addEventListener('resize', hide);
  }

  var report = document.querySelector('.report');
  if (!report) return;

  // The Key terms list gets its own look
  var kt = document.getElementById('key-terms');
  if (kt) {
    for (var e = kt.nextElementSibling; e && e.tagName !== 'H2'; e = e.nextElementSibling) {
      if (e.tagName === 'UL' || e.tagName === 'OL') e.classList.add('key-terms');
    }
  }

  // Tables scroll sideways inside their own box on small screens
  report.querySelectorAll('table').forEach(function (t) {
    var box = document.createElement('div');
    box.className = 'table-scroll';
    t.parentNode.insertBefore(box, t);
    box.appendChild(t);
    var cols = t.rows[0] ? t.rows[0].cells.length : 0;
    if (cols >= 4) t.classList.add('wide');
    // On phones, each row becomes a card with its column names as labels
    var labels = t.rows[0] ? Array.prototype.map.call(t.rows[0].cells, function (c) { return c.textContent.trim(); }) : [];
    if (cols >= 3) t.classList.add('stack');
    Array.prototype.forEach.call(t.rows, function (r, ri) {
      if (ri === 0) return;
      Array.prototype.forEach.call(r.cells, function (c, ci) {
        if (labels[ci]) c.setAttribute('data-label', labels[ci]);
        if (/^signal$/i.test(labels[ci] || '')) {
          var v = c.textContent.trim().toLowerCase();
          if (/^mild warning/.test(v)) c.classList.add('sig-mild');
          else if (/^warning/.test(v)) c.classList.add('sig-warn');
          else if (/^reassuring/.test(v)) c.classList.add('sig-ok');
        }
      });
    });
  });

  // The notes before the first section read as a quiet box
  for (var n = report.firstElementChild; n && n.tagName !== 'H2'; n = n.nextElementSibling) {
    if (n.tagName === 'P') n.classList.add('report-note');
  }

  // In numbered lists, a bold lead that ends a sentence gets its own line
  report.querySelectorAll('ol:not(.sources) > li > strong:first-child').forEach(function (b) {
    var prev = b.previousSibling;
    if (prev && prev.nodeType === 3 && prev.nodeValue.trim()) return;
    if (/[.:]$/.test(b.textContent.trim())) b.classList.add('lead');
  });

  // "On this page" from the section headings
  var toc = document.getElementById('toc');
  var heads = report.querySelectorAll('h2');
  if (toc && heads.length > 2) {
    var ol = toc.querySelector('ol');
    heads.forEach(function (h) {
      if (!h.id) return;
      var li = document.createElement('li');
      var a = document.createElement('a');
      a.href = '#' + h.id;
      a.textContent = h.textContent.replace(/^\d+\.\s*/, '');
      li.appendChild(a);
      ol.appendChild(li);
    });
    toc.setAttribute('data-ready', '');
  }

  // Number the source list and turn [n] citations into links to it
  var srcHead = null;
  heads.forEach(function (h) { if (/sources/i.test(h.textContent)) srcHead = h; });
  if (!srcHead) return;
  if (!document.getElementById('sources')) {
    var anchor = document.createElement('span');
    anchor.id = 'sources';
    anchor.className = 'anchor';
    srcHead.parentNode.insertBefore(anchor, srcHead);
  }
  var el = srcHead.nextElementSibling, list = null;
  while (el && el.tagName !== 'H2') {
    if (el.tagName === 'OL') { list = el; break; }
    el = el.nextElementSibling;
  }
  if (!list) return;
  list.classList.add('sources');
  var start = parseInt(list.getAttribute('start') || '1', 10);
  var max = 0;
  Array.prototype.forEach.call(list.children, function (li, i) {
    li.id = 'src-' + (start + i);
    max = start + i;
  });

  var walker = document.createTreeWalker(report, NodeFilter.SHOW_TEXT, {
    acceptNode: function (n) {
      if (!/\[\d+\]/.test(n.nodeValue)) return NodeFilter.FILTER_REJECT;
      for (var p = n.parentNode; p && p !== report; p = p.parentNode) {
        if (p.tagName === 'A' || p.tagName === 'CODE' || p === list) return NodeFilter.FILTER_REJECT;
      }
      return NodeFilter.FILTER_ACCEPT;
    }
  });
  var nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  nodes.forEach(function (n) {
    var frag = document.createDocumentFragment();
    var parts = n.nodeValue.split(/(\[\d+\])/);
    parts.forEach(function (part) {
      var m = /^\[(\d+)\]$/.exec(part);
      var num = m ? parseInt(m[1], 10) : 0;
      if (m && num >= start && num <= max) {
        var a = document.createElement('a');
        a.className = 'cite';
        a.href = '#src-' + num;
        a.textContent = part;
        a.title = (document.getElementById('src-' + num) || {}).textContent || '';
        frag.appendChild(a);
      } else if (part) {
        frag.appendChild(document.createTextNode(part));
      }
    });
    n.parentNode.replaceChild(frag, n);
  });
})();
