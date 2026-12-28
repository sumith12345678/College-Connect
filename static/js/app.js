/**
 * College Connect - Stage 1 Shared JavaScript
 *
 * Handles:
 * - CSRF-protected fetch helpers
 * - Mobile sidebar toggle
 * - Toast notifications
 * - Reusable delete confirmation modal
 * - Live AJAX list search, filter & pagination
 * - AJAX user activate/deactivate
 * - AJAX maintenance status update
 * - AJAX event registration approve/reject
 */

(function () {
  "use strict";

  function getCookie(name) {
    const cookieStr = document.cookie || "";
    const parts = cookieStr.split(";");
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i].trim();
      if (part.startsWith(name + "=")) {
        return decodeURIComponent(part.substring(name.length + 1));
      }
    }
    return "";
  }

  function getCSRFToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    if (meta && meta.content) {
      return meta.content;
    }
    return getCookie("csrftoken");
  }

  function showToast(message, variant) {
    let container = document.getElementById("ccToastContainer");
    if (!container) {
      container = document.createElement("div");
      container.id = "ccToastContainer";
      container.className = "toast-container cc-toast-container";
      document.body.appendChild(container);
    }

    const colorMap = {
      success: "text-bg-success",
      danger: "text-bg-danger",
      warning: "text-bg-warning",
      info: "text-bg-primary",
    };
    const bgClass = colorMap[variant] || "text-bg-dark";

    const toastEl = document.createElement("div");
    toastEl.className = `toast align-items-center border-0 ${bgClass}`;
    toastEl.setAttribute("role", "alert");
    toastEl.setAttribute("aria-live", "assertive");
    toastEl.setAttribute("aria-atomic", "true");
    toastEl.innerHTML = `
      <div class="d-flex">
        <div class="toast-body">${escapeHtml(message)}</div>
        <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>
      </div>
    `;
    container.appendChild(toastEl);

    if (window.bootstrap && window.bootstrap.Toast) {
      const toast = new window.bootstrap.Toast(toastEl, { delay: 3500 });
      toast.show();
      toastEl.addEventListener("hidden.bs.toast", () => toastEl.remove());
    } else {
      setTimeout(() => toastEl.remove(), 3500);
    }
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  // Mobile sidebar toggle
  function initSidebar() {
    const toggleBtn = document.getElementById("sidebarToggle");
    const sidebar = document.getElementById("ccSidebar");
    const backdrop = document.getElementById("ccBackdrop");
    if (!toggleBtn || !sidebar || !backdrop) return;

    function closeSidebar() {
      sidebar.classList.remove("show");
      backdrop.classList.remove("show");
    }

    toggleBtn.addEventListener("click", function () {
      sidebar.classList.toggle("show");
      backdrop.classList.toggle("show");
    });

    backdrop.addEventListener("click", closeSidebar);
  }

  // Reusable Delete Confirmation Modal
  function initConfirmModal() {
    const modal = document.getElementById("confirmDeleteModal");
    if (!modal) return;

    modal.addEventListener("show.bs.modal", function (event) {
      const button = event.relatedTarget;
      if (!button) return;

      const deleteUrl = button.getAttribute("data-delete-url") || "#";
      const title = button.getAttribute("data-delete-title") || "Confirm Delete";
      const body =
        button.getAttribute("data-delete-body") ||
        "Are you sure you want to delete this item? This action cannot be undone.";

      const form = modal.querySelector("#confirmDeleteForm");
      const titleEl = modal.querySelector("#confirmDeleteTitle");
      const bodyEl = modal.querySelector("#confirmDeleteBody");

      if (form) form.setAttribute("action", deleteUrl);
      if (titleEl) titleEl.textContent = title;
      if (bodyEl) bodyEl.textContent = body;
    });
  }

  // AJAX Live List Search, Filter, and Pagination
  function initAjaxList() {
    const form = document.querySelector("[data-ajax-filter-form]");
    const container = document.querySelector("[data-ajax-container]");
    if (!form || !container) return;

    let timer = null;

    function fetchUpdatedList(url) {
      container.classList.add("cc-loading");
      fetch(url, {
        headers: { "X-Requested-With": "XMLHttpRequest" },
      })
        .then((res) => {
          if (!res.ok) throw new Error("Request failed");
          return res.text();
        })
        .then((html) => {
          const parser = new DOMParser();
          const doc = parser.parseFromString(html, "text/html");
          const newContainer = doc.querySelector("[data-ajax-container]");
          if (newContainer) {
            container.innerHTML = newContainer.innerHTML;
            if (window.history && window.history.replaceState) {
              window.history.replaceState({}, "", url);
            }
          }
        })
        .catch(() => {
          showToast("Failed to refresh list. Please try again.", "danger");
        })
        .finally(() => {
          container.classList.remove("cc-loading");
        });
    }

    function buildUrlFromForm() {
      const action = form.getAttribute("action") || window.location.pathname;
      const params = new URLSearchParams(new FormData(form));
      const cleanParams = new URLSearchParams();
      params.forEach((value, key) => {
        if (String(value).trim() !== "") {
          cleanParams.set(key, value);
        }
      });
      const qs = cleanParams.toString();
      return qs ? `${action}?${qs}` : action;
    }

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      fetchUpdatedList(buildUrlFromForm());
    });

    form.querySelectorAll('input[type="search"], input[type="text"]').forEach((input) => {
      input.addEventListener("input", function () {
        clearTimeout(timer);
        timer = setTimeout(() => {
          fetchUpdatedList(buildUrlFromForm());
        }, 300);
      });
    });

    form.querySelectorAll("select").forEach((select) => {
      select.addEventListener("change", function () {
        fetchUpdatedList(buildUrlFromForm());
      });
    });

    container.addEventListener("click", function (e) {
      const link = e.target.closest("a.page-link");
      if (!link || !link.getAttribute("href") || link.closest(".disabled")) return;
      e.preventDefault();
      fetchUpdatedList(link.getAttribute("href"));
    });
  }

  // AJAX Activate / Deactivate User
  function initToggleActive() {
    document.addEventListener("click", function (e) {
      const btn = e.target.closest(".js-toggle-active");
      if (!btn) return;
      e.preventDefault();

      const url = btn.getAttribute("data-url");
      const userId = btn.getAttribute("data-user-id");
      if (!url) return;

      btn.disabled = true;
      fetch(url, {
        method: "POST",
        headers: {
          "X-CSRFToken": getCSRFToken(),
          "X-Requested-With": "XMLHttpRequest",
          Accept: "application/json",
        },
      })
        .then((res) => res.json().then((data) => ({ ok: res.ok, data })))
        .then(({ ok, data }) => {
          if (!ok || !data.success) {
            showToast(data.error || "Could not update user status.", "danger");
            return;
          }

          const badge = document.querySelector(`[data-user-status-badge="${userId}"]`);
          if (badge) {
            if (data.is_active) {
              badge.className = "badge bg-success-subtle text-success border border-success-subtle";
              badge.textContent = "Active";
            } else {
              badge.className = "badge bg-secondary-subtle text-secondary border border-secondary-subtle";
              badge.textContent = "Inactive";
            }
          }

          if (data.is_active) {
            btn.className = "btn btn-sm btn-outline-warning js-toggle-active";
            btn.innerHTML = '<i class="bi bi-person-slash"></i><span class="d-none d-xl-inline ms-1">Deactivate</span>';
            btn.setAttribute("title", "Deactivate User");
          } else {
            btn.className = "btn btn-sm btn-outline-success js-toggle-active";
            btn.innerHTML = '<i class="bi bi-person-check"></i><span class="d-none d-xl-inline ms-1">Activate</span>';
            btn.setAttribute("title", "Activate User");
          }

          const activeStat = document.getElementById("statActiveUsers");
          const inactiveStat = document.getElementById("statInactiveUsers");
          if (activeStat && data.active_count !== undefined) activeStat.textContent = data.active_count;
          if (inactiveStat && data.inactive_count !== undefined) inactiveStat.textContent = data.inactive_count;

          showToast(data.message, "success");
        })
        .catch(() => {
          showToast("Network error while updating user status.", "danger");
        })
        .finally(() => {
          btn.disabled = false;
        });
    });
  }

  // AJAX Maintenance Status Update (dropdown in list or button on detail)
  function initMaintenanceStatus() {
    document.addEventListener("change", function (e) {
      const select = e.target.closest(".js-maintenance-status");
      if (!select) return;

      const url = select.getAttribute("data-url");
      const reqId = select.getAttribute("data-request-id");
      const status = select.value;
      if (!url) return;

      select.disabled = true;
      fetch(url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCSRFToken(),
          "X-Requested-With": "XMLHttpRequest",
          Accept: "application/json",
        },
        body: JSON.stringify({ status: status }),
      })
        .then((res) => res.json().then((data) => ({ ok: res.ok, data })))
        .then(({ ok, data }) => {
          if (!ok || !data.success) {
            showToast(data.error || "Could not update status.", "danger");
            return;
          }

          const badge = document.querySelector(`[data-maintenance-badge="${reqId}"]`);
          if (badge) {
            badge.className = `badge ${data.badge_class}`;
            badge.textContent = data.status_display;
          }
          if (data.counts) {
            const setCount = (id, val) => {
              const el = document.getElementById(id);
              if (el && val !== undefined) el.textContent = val;
            };
            setCount("maintCountAll", data.counts.all);
            setCount("maintCountPending", data.counts.pending);
            setCount("maintCountInProgress", data.counts.in_progress);
            setCount("maintCountResolved", data.counts.resolved);
          }
          showToast(data.message, "success");
        })
        .catch(() => {
          showToast("Network error while updating maintenance status.", "danger");
        })
        .finally(() => {
          select.disabled = false;
        });
    });

    const detailForm = document.getElementById("maintenanceAjaxForm");
    if (detailForm) {
      detailForm.addEventListener("submit", function (e) {
        e.preventDefault();
        const url = detailForm.getAttribute("data-ajax-url");
        if (!url) {
          detailForm.submit();
          return;
        }
        const status = detailForm.querySelector('[name="status"]').value;
        const adminRemarks = detailForm.querySelector('[name="admin_remarks"]').value;
        const submitBtn = detailForm.querySelector('button[type="submit"]');
        if (submitBtn) submitBtn.disabled = true;

        fetch(url, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": getCSRFToken(),
            "X-Requested-With": "XMLHttpRequest",
            Accept: "application/json",
          },
          body: JSON.stringify({ status: status, admin_remarks: adminRemarks }),
        })
          .then((res) => res.json().then((data) => ({ ok: res.ok, data })))
          .then(({ ok, data }) => {
            if (!ok || !data.success) {
              showToast(data.error || "Update failed.", "danger");
              return;
            }
            const badge = document.getElementById("detailMaintenanceBadge");
            const updatedAt = document.getElementById("detailUpdatedAt");
            if (badge) {
              badge.className = `badge ${data.badge_class}`;
              badge.textContent = data.status_display;
            }
            if (updatedAt && data.updated_at) {
              updatedAt.textContent = data.updated_at;
            }
            showToast(data.message, "success");
          })
          .catch(() => {
            showToast("Network error while saving update.", "danger");
          })
          .finally(() => {
            if (submitBtn) submitBtn.disabled = false;
          });
      });
    }
  }

  // AJAX Event Registration Approve / Reject
  function initRegistrationActions() {
    document.addEventListener("click", function (e) {
      const btn = e.target.closest(".js-reg-action");
      if (!btn) return;
      e.preventDefault();

      const url = btn.getAttribute("data-url");
      const regId = btn.getAttribute("data-reg-id");
      const status = btn.getAttribute("data-status");
      if (!url || !status) return;

      const row = btn.closest("tr");
      row?.querySelectorAll(".js-reg-action").forEach((b) => (b.disabled = true));

      fetch(url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCSRFToken(),
          "X-Requested-With": "XMLHttpRequest",
          Accept: "application/json",
        },
        body: JSON.stringify({ status: status }),
      })
        .then((res) => res.json().then((data) => ({ ok: res.ok, data })))
        .then(({ ok, data }) => {
          if (!ok || !data.success) {
            showToast(data.error || "Action failed.", "danger");
            return;
          }

          const badge = document.querySelector(`[data-reg-badge="${regId}"]`);
          if (badge) {
            badge.className = `badge ${data.badge_class}`;
            badge.textContent = data.status_display;
          }

          if (data.counts) {
            const setText = (id, val) => {
              const el = document.getElementById(id);
              if (el) el.textContent = val;
            };
            setText("regCountTotal", data.counts.total);
            setText("regCountPending", data.counts.pending);
            setText("regCountApproved", data.counts.approved);
            setText("regCountRejected", data.counts.rejected);
          }

          showToast(data.message, data.status === "approved" ? "success" : "warning");
        })
        .catch(() => {
          showToast("Network error while updating registration.", "danger");
        })
        .finally(() => {
          row?.querySelectorAll(".js-reg-action").forEach((b) => (b.disabled = false));
        });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initSidebar();
    initConfirmModal();
    initAjaxList();
    initToggleActive();
    initMaintenanceStatus();
    initRegistrationActions();
  });

  window.CollegeConnect = {
    getCSRFToken: getCSRFToken,
    showToast: showToast,
  };
})();
