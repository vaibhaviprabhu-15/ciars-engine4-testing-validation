document.addEventListener("DOMContentLoaded", () => {
  // Mobile sidebar toggle
  const sidebarToggle = document.getElementById("sidebar-toggle");
  const sidebar = document.getElementById("app-sidebar");
  if (sidebarToggle && sidebar) {
    sidebarToggle.addEventListener("click", () => {
      sidebar.classList.toggle("open");
    });
  }

  // Toggle custom ranking weights panel
  const profileSelect = document.getElementById("ranking_profile");
  const customWeightsPanel = document.getElementById("custom-weights-panel");
  if (profileSelect && customWeightsPanel) {
    const syncCustomPanel = () => {
      customWeightsPanel.style.display = profileSelect.value === "custom" ? "block" : "none";
    };
    profileSelect.addEventListener("change", syncCustomPanel);
    syncCustomPanel();
  }

  // Dynamic equipment requirement rows
  const addEqBtn = document.getElementById("add-equipment-row");
  const eqContainer = document.getElementById("equipment-rows");
  const eqTemplate = document.getElementById("equipment-row-template");
  if (addEqBtn && eqContainer && eqTemplate) {
    addEqBtn.addEventListener("click", () => {
      const clone = eqTemplate.content.cloneNode(true);
      eqContainer.appendChild(clone);
    });
    eqContainer.addEventListener("click", (e) => {
      if (e.target.classList.contains("remove-eq-row")) {
        e.target.closest(".eq-req-row").remove();
      }
    });
  }

  // Side-by-side comparison bar limit (2-3 facilities)
  const compareForm = document.getElementById("compare-form");
  if (compareForm) {
    const checkboxes = compareForm.querySelectorAll(".compare-check");
    const compareBtn = document.getElementById("compare-submit-btn");
    const updateCompareState = () => {
      const checked = Array.from(checkboxes).filter((c) => c.checked);
      if (compareBtn) {
        compareBtn.disabled = checked.length < 2 || checked.length > 3;
        compareBtn.textContent = `Compare Selected (${checked.length})`;
      }
    };
    checkboxes.forEach((cb) => cb.addEventListener("change", updateCompareState));
    updateCompareState();
  }

  // Dynamic dependent dropdowns on Timetable forms (Program -> Groups & Subjects)
  const ttProg = document.getElementById("program_id");
  const ttGroup = document.getElementById("student_group_id");
  const ttSubject = document.getElementById("subject_id");
  if (ttProg && ttGroup && ttSubject && ttProg.dataset.apiBase) {
    ttProg.addEventListener("change", async () => {
      const progId = ttProg.value;
      if (!progId) return;
      try {
        const resp = await fetch(`${ttProg.dataset.apiBase}/${progId}`);
        if (!resp.ok) return;
        const data = await resp.json();
        ttGroup.innerHTML = "";
        data.groups.forEach((g) => {
          const opt = document.createElement("option");
          opt.value = g.id;
          opt.textContent = g.label;
          ttGroup.appendChild(opt);
        });
        ttSubject.innerHTML = "";
        data.subjects.forEach((s) => {
          const opt = document.createElement("option");
          opt.value = s.id;
          opt.textContent = s.label;
          ttSubject.appendChild(opt);
        });
      } catch (_err) {
        // Fallback: server-side validation still handles full lists
      }
    });
  }
});
