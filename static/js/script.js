document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-copy]").forEach(button => {
    button.addEventListener("click", async () => {
      const input = document.querySelector(button.dataset.copy);
      if (!input) return;
      try {
        await navigator.clipboard.writeText(input.value);
        button.textContent = "Copied!";
      } catch (error) {
        input.select();
        document.execCommand("copy");
        button.textContent = "Copied!";
      }
      setTimeout(() => button.textContent = "Copy link", 1800);
    });
  });

  const questionList = document.getElementById("question-list");
  const addButton = document.getElementById("add-question");
  if (questionList && addButton) {
    addButton.addEventListener("click", () => {
      const row = document.createElement("div");
      row.className = "question-editor";
      row.innerHTML = '<span class="drag-mark">☰</span><input name="questions" placeholder="Enter a clarification question" required><button type="button" class="remove-question" aria-label="Remove question">×</button>';
      questionList.appendChild(row);
      row.querySelector("input").focus();
    });
    questionList.addEventListener("click", event => {
      if (event.target.classList.contains("remove-question")) {
        event.target.closest(".question-editor").remove();
      }
    });
  }

  document.querySelectorAll(".not-sure-toggle").forEach(toggle => {
    toggle.addEventListener("change", () => {
      const field = document.querySelector(`[name="${toggle.dataset.target}"]`);
      if (!field) return;
      if (toggle.checked) {
        field.value = "Not Sure";
        field.dataset.notSure = "true";
      } else if (field.value === "Not Sure") {
        field.value = "";
        delete field.dataset.notSure;
      }
    });
  });

  document.querySelectorAll("form").forEach(form => {
    form.addEventListener("submit", event => {
      const confirmMessage = event.submitter?.dataset.confirm;
      if (confirmMessage && !window.confirm(confirmMessage)) {
        event.preventDefault();
        return;
      }
      if (event.submitter?.dataset.loading) {
        event.submitter.disabled = true;
        event.submitter.textContent = event.submitter.dataset.loading;
      }
    });
  });

  document.querySelectorAll(".flash-close").forEach(button => {
    button.addEventListener("click", () => button.closest(".flash").remove());
  });
});
