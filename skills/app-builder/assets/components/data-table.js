(() => {
  'use strict';

  const mountedRoots = new WeakMap();

  function mount(container, { columns, rows, pageSize }) {
    if (!Number.isInteger(pageSize) || pageSize < 1) {
      throw new RangeError('pageSize 必须为正整数');
    }

    const doc = container.ownerDocument;
    const root = doc.createElement('div');
    root.className = 'app-builder-data-table';
    const viewport = doc.createElement('div');
    viewport.style.overflowX = 'auto';

    const table = doc.createElement('table');
    table.style.width = '100%';
    table.style.borderSpacing = '0.5em';
    table.style.whiteSpace = 'pre-wrap';
    table.style.overflowWrap = 'anywhere';
    const heading = table.createTHead().insertRow();
    for (const column of columns) {
      const header = doc.createElement('th');
      header.scope = 'col';
      header.style.textAlign = 'start';
      header.textContent = column.label;
      heading.append(header);
    }
    const body = table.createTBody();
    viewport.append(table);

    const pager = doc.createElement('nav');
    pager.setAttribute('aria-label', '表格分页');
    pager.style.display = 'flex';
    pager.style.flexWrap = 'wrap';
    pager.style.alignItems = 'center';
    pager.style.gap = '0.5em';

    function button(label, onClick) {
      const control = doc.createElement('button');
      control.type = 'button';
      control.textContent = label;
      control.addEventListener('click', onClick);
      return control;
    }

    const pageCount = Math.ceil(rows.length / pageSize);
    let page = 0;
    const first = button('首页', () => render(0));
    const previous = button('上一页', () => render(page - 1));
    const next = button('下一页', () => render(page + 1));
    const last = button('末页', () => render(pageCount - 1));
    const status = doc.createElement('span');
    status.setAttribute('role', 'status');
    pager.append(first, previous, status, next, last);
    root.append(viewport, pager);

    function render(requestedPage) {
      page = Math.max(0, Math.min(requestedPage, pageCount - 1));
      const start = page * pageSize;
      const end = Math.min(start + pageSize, rows.length);
      const fragment = doc.createDocumentFragment();
      for (let index = start; index < end; index++) {
        const record = rows[index];
        const row = doc.createElement('tr');
        for (const { key } of columns) {
          const value = Object.hasOwn(record, key) ? record[key] : null;
          row.insertCell().textContent = value == null ? '—' : String(value);
        }
        fragment.append(row);
      }
      body.replaceChildren(fragment);
      first.disabled = previous.disabled = page === 0;
      last.disabled = next.disabled = page + 1 >= pageCount;
      status.textContent = pageCount ? `第 ${page + 1} 页，共 ${pageCount} 页` : '暂无数据';
    }

    render(0);
    const previousRoot = mountedRoots.get(container);
    if (previousRoot && previousRoot.parentNode === container) {
      previousRoot.replaceWith(root);
    } else {
      container.append(root);
    }
    mountedRoots.set(container, root);
  }

  globalThis.AppBuilderDataTable = { mount };
})();
