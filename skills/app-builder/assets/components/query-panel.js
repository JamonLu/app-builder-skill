/* 查询面板收集筛选值，调用方负责发起查询。 */
(function (root) {
  'use strict';

  function mount(container, options) {
    if (!container || typeof container.appendChild !== 'function') {
      throw new TypeError('查询面板需要有效的容器');
    }
    options = options || {};
    var fields = Array.isArray(options.fields) ? options.fields : [];
    var resetMode = options.resetMode === 'query' ? 'query' : 'restore';
    var onQuery = typeof options.onQuery === 'function' ? options.onQuery : function () {};
    var form = container.ownerDocument.createElement('form');
    form.className = 'app-builder-query-panel';
    var controls = Object.create(null);

    fields.forEach(function (field) {
      var row = container.ownerDocument.createElement('label');
      var caption = container.ownerDocument.createElement('span');
      var select = container.ownerDocument.createElement('select');
      caption.textContent = String(field.label == null ? field.key : field.label);
      select.name = String(field.key);
      (Array.isArray(field.options) ? field.options : []).forEach(function (item) {
        var option = container.ownerDocument.createElement('option');
        option.textContent = String(item.label == null ? item.value : item.label);
        option.value = String(item.value);
        option.__queryPanelValue = item.value;
        select.appendChild(option);
      });
      var initialIndex = (field.options || []).findIndex(function (item) {
        return Object.is(item.value, field.initial);
      });
      if (initialIndex >= 0) select.selectedIndex = initialIndex;
      else select.selectedIndex = -1;
      row.appendChild(caption);
      row.appendChild(select);
      form.appendChild(row);
      Object.defineProperty(controls, field.key, {
        value: { select: select, initial: field.initial }, enumerable: true, configurable: true
      });
    });

    var queryButton = container.ownerDocument.createElement('button');
    queryButton.type = 'submit';
    queryButton.textContent = '查询';
    var resetButton = container.ownerDocument.createElement('button');
    resetButton.type = 'reset';
    resetButton.textContent = '重置';
    form.appendChild(queryButton);
    form.appendChild(resetButton);
    form.addEventListener('submit', function (event) {
      event.preventDefault();
      var values = Object.create(null);
      Object.keys(controls).forEach(function (key) {
        var control = controls[key];
        var option = control.select.options[control.select.selectedIndex];
        Object.defineProperty(values, key, { value: option ? option.__queryPanelValue : control.initial, enumerable: true, configurable: true, writable: true });
      });
      onQuery(values);
    });
    form.addEventListener('reset', function (event) {
      event.preventDefault();
      Object.keys(controls).forEach(function (key) {
        var control = controls[key];
        var index = Array.prototype.findIndex.call(control.select.options, function (option) {
          return Object.is(option.__queryPanelValue, control.initial);
        });
        control.select.selectedIndex = index;
      });
      if (resetMode === 'query') {
        var values = Object.create(null);
        Object.keys(controls).forEach(function (key) {
          Object.defineProperty(values, key, { value: controls[key].initial, enumerable: true, configurable: true, writable: true });
        });
        onQuery(values);
      }
    });
    container.appendChild(form);
    return { element: form, destroy: function () { if (form.parentNode) form.parentNode.removeChild(form); } };
  }

  root.AppBuilderQueryPanel = { mount: mount };
}(globalThis));
