// Smart Inventory - live search, status filter, and small UI helpers.

document.addEventListener("DOMContentLoaded", function () {
  // ---- Live search + status filter ----
  var search = document.getElementById("search");
  var filter = document.getElementById("status-filter");
  var table = document.getElementById("product-table");
  var noResults = document.getElementById("no-results");

  function applyFilters() {
    if (!table) return;
    var text = search.value.trim().toLowerCase();
    var status = filter.value;
    var visible = 0;
    table.querySelectorAll("tbody tr[data-name]").forEach(function (row) {
      var matchText = row.dataset.name.indexOf(text) !== -1;
      var matchStatus = status === "all" || row.dataset.status === status;
      row.hidden = !(matchText && matchStatus);
      if (!row.hidden) visible++;
    });
    noResults.hidden = visible > 0 || !table.querySelector("tbody tr[data-name]");
  }

  if (search && filter) {
    search.addEventListener("input", applyFilters);
    filter.addEventListener("change", applyFilters);
  }

  // ---- Confirm before delete ----
  document.querySelectorAll("form.js-confirm").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      if (!confirm(form.dataset.confirm || "Are you sure?")) e.preventDefault();
    });
  });

});
