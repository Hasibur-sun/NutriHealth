// Checks for new messages every 5 seconds. Both message pages use this file.

const messageList = document.getElementById("message-list");
const conversationList = document.getElementById("conversation-list");
const unreadTotal = document.getElementById("unread-total");
const fileInput = document.getElementById("message-file");

// The id of the newest message on the page. We only ask for newer ones.
let lastId = Number(messageList.dataset.lastId);
let oldConversations = "";

// Scroll to the newest message.
function scrollToNewest() {
  messageList.scrollTop = messageList.scrollHeight;
}

// Add the new messages below the old ones.
function showNewMessages(data) {
  // Ignore an answer without new messages, or one that we already showed.
  if (data.last_id <= lastId) {
    return;
  }
  // The first message replaces the "no messages yet" text.
  if (lastId === 0) {
    messageList.innerHTML = "";
    messageList.classList.remove("new-conversation");
  }
  // Django made this HTML from a template, so the message text is already escaped.
  messageList.insertAdjacentHTML("beforeend", data.messages_html);
  lastId = data.last_id;
  scrollToNewest();
}

// Update the conversation list and the unread number in the sidebar.
function showConversations(data) {
  if (data.conversations_html !== oldConversations) {
    conversationList.innerHTML = data.conversations_html;
    oldConversations = data.conversations_html;
  }
  if (unreadTotal) {
    unreadTotal.textContent = data.unread_total;
  }
}

// Ask Django for new messages.
async function checkMessages() {
  // Do not mark messages as read while the person is looking at another tab.
  if (document.hidden) {
    return;
  }
  try {
    const response = await fetch(messageList.dataset.url + "?after=" + lastId);
    const data = await response.json();
    showNewMessages(data);
    showConversations(data);
  } catch (error) {
    // For example no internet. The next check tries again.
    console.log("Could not check for new messages.", error);
  }
}

// Files cannot be sent yet, so say it instead of losing the file silently.
if (fileInput) {
  fileInput.addEventListener("change", function () {
    fileInput.value = "";
    document.getElementById("composer-status").textContent = "Files cannot be sent. Please write a message.";
  });
}

scrollToNewest();
setInterval(checkMessages, 5000);
