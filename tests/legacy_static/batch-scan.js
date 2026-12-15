(function () {
  var form = document.getElementById("batch-lookup");
  if (!form) return;
  var input = document.getElementById("batch-code");
  var status = document.getElementById("scan-status");
  if (typeof Html5QrcodeScanner === "undefined") {
    status.textContent = "Scanner could not load. Enter the batch code below.";
    return;
  }
  var submitted = false;
  var scanner = new Html5QrcodeScanner("qr-reader", {
    fps: 10,
    qrbox: 220
  }, false);
  scanner.render(function (decodedText) {
    if (submitted) return;
    if (!/^SI-BATCH-[1-9][0-9]{0,17}$/i.test(decodedText.trim())) {
      status.textContent = "This image does not contain a Smart Inventory batch code.";
      return;
    }
    submitted = true;
    input.value = decodedText.trim();
    status.textContent = "Batch found. Opening its details…";
    form.requestSubmit();
  });
}());
