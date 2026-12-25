// Marks the notifications as read when the user opens the popover.

const notificationPanel = document.getElementById("notifications");
const notificationButton = document.getElementById("notification-button");

async function markNotificationsRead() {
  // The popover is open when the address ends with #notifications.
  // The button only has this class (the red dot) while something is unread.
  const isOpen = location.hash === "#notifications";
  if (!isOpen || !notificationButton.classList.contains("has-notifications")) {
    return;
  }
  // The logout form already contains the CSRF token, so reuse it.
  const data = new FormData(document.getElementById("logout-form"));
  data.append("last_id", notificationPanel.dataset.lastId);
  const response = await fetch(notificationPanel.dataset.url, { method: "POST", body: data });
  if (response.ok) {
    notificationButton.classList.remove("has-notifications");
  }
}

window.addEventListener("hashchange", markNotificationsRead);
markNotificationsRead();
