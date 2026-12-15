// Presentation-only charts, using the same inventory snapshot as the dashboard.
(function () {
  'use strict';
  var payload = document.getElementById('inventory-chart-data');
  if (!payload) return;
  var health = document.getElementById('stock-health-chart');
  var value = document.getElementById('stock-value-chart');
  var category = document.getElementById('category-chart');
  var monthly = document.getElementById('monthly-chart');
  if (!health && !value && !category && !monthly) return;
  if (typeof Chart === 'undefined') {
    document.getElementById('charts-unavailable').hidden = false;
    [health, value, category, monthly].forEach(function (canvas) {
      if (canvas) canvas.parentElement.hidden = true;
    });
    return;
  }
  var data = JSON.parse(payload.textContent);
  var reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var money = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 });
  var compactMoney = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', notation: 'compact', maximumFractionDigits: 1 });
  var textColor = '#7d8093';
  var font = { family: 'Segoe UI, Arial, sans-serif', size: 11 };
  if (health) {
    new Chart(health, {
      type: 'doughnut',
      data: {
        labels: ['In Stock', 'Low Stock', 'Out of Stock'],
        datasets: [{ data: data.status, backgroundColor: ['#7950e9', '#f3bd6c', '#e58b9b'], borderColor: '#ffffff', borderWidth: 5, hoverOffset: 5 }]
      },
      options: {
        responsive: true, maintainAspectRatio: false, cutout: '74%', animation: reducedMotion ? false : { duration: 600 },
        plugins: {
          legend: { position: 'bottom', labels: { color: textColor, font: font, usePointStyle: true, pointStyle: 'circle', padding: 20, boxWidth: 8, boxHeight: 8 } },
          tooltip: { callbacks: { label: function (context) {
            var total = data.status.reduce(function (sum, count) { return sum + count; }, 0);
            return context.label + ': ' + context.raw + ' products (' + Math.round(context.raw / total * 100) + '%)';
          } } }
        }
      }
    });
  }
  if (value) {
    var topProducts = data.products.slice().sort(function (a, b) { return b.value - a.value; }).slice(0, 8);
    new Chart(value, {
      type: 'bar',
      data: {
        labels: topProducts.map(function (product) { return product.name; }),
        datasets: [{ label: 'Stock value', data: topProducts.map(function (product) { return product.value; }), backgroundColor: '#a38ae9', hoverBackgroundColor: '#7950e9', borderRadius: 5, maxBarThickness: 26 }]
      },
      options: {
        indexAxis: 'y', responsive: true, maintainAspectRatio: false, animation: reducedMotion ? false : { duration: 600 },
        scales: {
          x: { beginAtZero: true, border: { display: false }, grid: { color: '#f0edf7' }, ticks: { color: textColor, font: font, maxTicksLimit: 4, callback: function (amount) { return compactMoney.format(amount); } } },
          y: { border: { display: false }, grid: { display: false }, ticks: { autoSkip: false, color: textColor, font: font, callback: function (index) { var label = this.getLabelForValue(index); return label.length > 20 ? label.slice(0, 19) + '\u2026' : label; } } }
        },
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: function (context) { return 'Stock value: ' + money.format(context.raw); } } } }
      }
    });
  }
  if (category) {
    new Chart(category, {
      type: 'bar',
      data: { labels: data.categories.labels, datasets: [{ label: 'Stock units', data: data.categories.units, backgroundColor: '#a38ae9', borderRadius: 5, maxBarThickness: 38 }] },
      options: {
        responsive: true, maintainAspectRatio: false, animation: reducedMotion ? false : { duration: 600 },
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0, color: textColor }, grid: { color: '#f0edf7' } },
          x: { ticks: { color: textColor, font: font }, grid: { display: false } }
        },
        plugins: { legend: { display: false } }
      }
    });
  }
  if (monthly) {
    new Chart(monthly, {
      type: 'bar',
      data: {
        labels: data.monthly.labels,
        datasets: [
          { label: 'Stock In', data: data.monthly.incoming, backgroundColor: '#7950e9', borderRadius: 4 },
          { label: 'Stock Out', data: data.monthly.outgoing, backgroundColor: '#c6b4ef', borderRadius: 4 }
        ]
      },
      options: {
        responsive: true, maintainAspectRatio: false, animation: reducedMotion ? false : { duration: 600 },
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0, color: textColor }, grid: { color: '#f0edf7' } },
          x: { ticks: { color: textColor, font: font, maxRotation: 45 }, grid: { display: false } }
        },
        plugins: { legend: { position: 'bottom', labels: { color: textColor, font: font, usePointStyle: true } } }
      }
    });
  }
})();
