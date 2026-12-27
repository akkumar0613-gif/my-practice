(function () {
  "use strict";

  var searchInput = document.getElementById("toolkitSearch");
  var filterRow = document.getElementById("categoryFilters");
  var cards = Array.prototype.slice.call(document.querySelectorAll(".toolkit-card"));
  var countEl = document.getElementById("toolkitCount");
  var emptyEl = document.getElementById("toolkitEmpty");
  var activeCat = "all";

  function applyFilters() {
    var q = (searchInput ? searchInput.value : "").trim().toLowerCase();
    var shown = 0;

    cards.forEach(function (card) {
      var matchCat = activeCat === "all" || card.dataset.cat === activeCat;
      var matchQ = !q || (card.dataset.search || "").indexOf(q) !== -1;
      var visible = matchCat && matchQ;
      card.classList.toggle("hidden", !visible);
      if (visible) shown++;
    });

    if (countEl) {
      countEl.textContent = shown + " repos dikh rahe hain";
    }
    if (emptyEl) {
      emptyEl.classList.toggle("hidden", shown !== 0);
    }
  }

  if (searchInput) {
    searchInput.addEventListener("input", applyFilters);
  }

  if (filterRow) {
    filterRow.addEventListener("click", function (e) {
      var btn = e.target.closest(".filter-pill");
      if (!btn) return;
      activeCat = btn.dataset.cat || "all";
      filterRow.querySelectorAll(".filter-pill").forEach(function (b) {
        b.classList.toggle("active", b === btn);
      });
      applyFilters();
    });
  }

  applyFilters();
})();
