(function () {
  var mode = document.getElementById('expiry-mode');
  var date = document.getElementById('incoming-expiry');
  if (!mode || !date) return;
  var direction = document.querySelector('select[name="direction"]');
  var batch = document.querySelector('select[name="batch_id"]');
  function update() {
    var incoming = !direction || direction.value === 'increase';
    var existing = batch && batch.value !== '';
    mode.disabled = !incoming || existing;
    date.required = incoming && !existing && mode.value === 'dated';
    date.disabled = !date.required;
  }
  [mode, direction, batch].forEach(function (field) {
    if (field) field.addEventListener('change', update);
  });
  update();
})();
