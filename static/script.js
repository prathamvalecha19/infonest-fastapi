// Grab DOM elements (may be null on login/register pages)
const chatInput    = document.getElementById('userinput');
const chatSendBtn  = document.getElementById('send-btn');
const faqSuggest   = document.getElementById('faq-suggest');
const micBtn       = document.getElementById('mic-btn');
const menuBtn      = document.getElementById('menu-btn');
const menuDropdown = document.getElementById('menu-dropdown');
const logoutBtn    = document.getElementById('logout-btn');
const clearBtn     = document.getElementById('clear-btn');
const historyBtn   = document.getElementById('history-btn');
const themeBtn     = document.getElementById('theme-btn');
const historyModal = document.getElementById('history-modal');
const historyList  = document.getElementById('history-list');
const chatBox      = document.getElementById('chat-box');

let faqSuggestList = [];
let faqSuggestIndex = -1;
let origInputValue = "";
let chatHistory = [];
let searchHistory = [];

// =========================
// THEME HANDLING
// =========================
if (themeBtn) {
    themeBtn.onclick = function () {
        document.body.classList.toggle('dark-mode');
        localStorage.setItem(
            'theme',
            document.body.classList.contains('dark-mode') ? 'dark' : 'light'
        );
    };
}

window.addEventListener('load', () => {
    if (localStorage.getItem('theme') === 'dark') {
        document.body.classList.add('dark-mode');
    }
    if (chatInput) chatInput.focus();
});

// =========================
// MENU / DROPDOWN
// =========================
if (menuBtn && menuDropdown) {
    menuBtn.onclick = () => menuDropdown.classList.toggle('hide');

    window.addEventListener('click', e => {
        if (!menuDropdown.contains(e.target) && e.target !== menuBtn && e.target !== themeBtn) {
            menuDropdown.classList.add('hide');
        }
    });
}

if (logoutBtn) {
    logoutBtn.onclick = () => { window.location = "/login"; };
}

if (clearBtn && chatBox) {
    clearBtn.onclick = function () {
        if (confirm("Clear chat?")) {
            chatHistory = [];
            updateChat(chatHistory);
        }
    };
}

if (historyBtn && historyModal && historyList) {
    historyBtn.onclick = function () {
        updateHistory();
        historyModal.classList.remove('hide');
    };
}

function hideHistory() {
    if (historyModal) historyModal.classList.add('hide');
}
window.hideHistory = hideHistory;

function updateHistory() {
    if (!historyList) return;
    historyList.innerHTML = "";
    searchHistory.slice().reverse().forEach(q => {
        const li = document.createElement('li');
        li.textContent = q;
        li.onclick = () => {
            if (chatInput) chatInput.value = q;
            hideHistory();
        };
        historyList.appendChild(li);
    });
}

// =========================
// FAQ AUTOCOMPLETE
// =========================
if (chatInput && faqSuggest) {
    chatInput.oninput = async function () {
        await autocompleteInput();
    };

    faqSuggest.onclick = function (e) {
        const el = e.target.closest('li');
        if (!el) return;
        chatInput.value = el.textContent;
        faqSuggest.innerHTML = "";
        faqSuggest.style.display = "none";
        chatInput.focus();
    };

    chatInput.onkeydown = function (e) {
        dropdownKeyboard(e);
    };

    chatInput.onblur = function () {
        setTimeout(() => {
            faqSuggest.style.display = "none";
        }, 150);
    };
}

async function autocompleteInput() {
    if (!chatInput || !faqSuggest) return;
    const txt = chatInput.value.trim();
    origInputValue = txt;

    if (txt.length < 2) {
        faqSuggest.style.display = "none";
        faqSuggestList = [];
        faqSuggestIndex = -1;
        return;
    }

    try {
        const resp = await fetch('/faq_suggestions', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ user_input: txt })
        });
        const data = await resp.json();
        faqSuggestList = data.suggestions || [];
        faqSuggestIndex = -1;

        if (faqSuggestList.length) {
            faqSuggest.innerHTML = faqSuggestList
                .map((q, idx) => `<li data-index="${idx}">${q}</li>`)
                .join('');
            faqSuggest.style.display = "";
        } else {
            faqSuggest.innerHTML = "";
            faqSuggest.style.display = "none";
        }
    } catch {
        // silently ignore autosuggest network issues
        faqSuggest.innerHTML = "";
        faqSuggest.style.display = "none";
    }
}

function dropdownKeyboard(e) {
    if (!faqSuggest || !chatInput) return;
    if (!faqSuggestList.length || !["ArrowDown", "ArrowUp", "Enter", "Escape"].includes(e.key)) return;

    let index = faqSuggestIndex;
    const list = faqSuggestList;
    const origVal = origInputValue;

    if (e.key === "ArrowDown") {
        index = Math.min(index + 1, list.length - 1);
    } else if (e.key === "ArrowUp") {
        index = Math.max(index - 1, 0);
    } else if (e.key === "Enter" && index >= 0) {
        chatInput.value = list[index];
        faqSuggest.innerHTML = "";
        faqSuggest.style.display = "none";
        sendMessageChat();
        e.preventDefault();
        return;
    } else if (e.key === "Escape") {
        faqSuggest.innerHTML = "";
        faqSuggest.style.display = "none";
        faqSuggestIndex = -1;
        chatInput.value = origVal;
        return;
    }

    if (index >= 0 && index < list.length) {
        chatInput.value = list[index];
    } else {
        chatInput.value = origVal;
    }

    Array.from(faqSuggest.children).forEach((li, i) => {
        li.classList.toggle('selected', i === index);
    });

    faqSuggestIndex = index;
}

// =========================
// CHAT SEND + UI
// =========================
if (chatSendBtn && chatInput) {
    chatSendBtn.onclick = sendMessageChat;
    chatInput.onkeypress = e => {
        if (e.key === "Enter") {
            e.preventDefault();
            sendMessageChat();
        }
    };
}

async function sendMessageChat() {
    if (!chatInput || !chatBox) return;

    faqSuggest.innerHTML = "";
    faqSuggest.style.display = "none";

    const msg = chatInput.value.trim();
    if (!msg) return;

    chatHistory.push({ who: "user", text: msg });
    updateChat(chatHistory);
    searchHistory.push(msg);
    updateHistory();
    chatInput.value = "";

    // typing placeholder
    const typingEl = appendMessage("InfoNest is thinking...", "bot", true);

    try {
        const res = await fetch('/get_response', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ user_input: msg })
        });

        let data = {};
        try { data = await res.json(); } catch { data = {}; }

        if (typingEl) typingEl.remove();

        if (data.answer) {
            chatHistory.push({ who: "bot", text: data.answer });
        } else {
            chatHistory.push({ who: "bot", text: "Sorry, I could not understand the response." });
        }

        updateChat(chatHistory);
    } catch (err) {
        if (typingEl) typingEl.remove();
        chatHistory.push({ who: "bot", text: "Network error. Check server." });
        updateChat(chatHistory);
    }
}

// Render helpers
function appendMessage(text, who, isTyping = false) {
    if (!chatBox) return null;
    const d = document.createElement('div');
    d.className = 'message ' + (who === 'user' ? 'user-message' : 'bot-message');
    if (isTyping) d.classList.add('typing-message');
    d.textContent = text;
    chatBox.appendChild(d);
    chatBox.scrollTop = chatBox.scrollHeight;
    return d;
}

function updateChat(messages) {
    if (!chatBox) return;
    chatBox.innerHTML = "";
    messages.forEach(m => appendMessage(m.text, m.who));
}

// =========================
// SPEECH TO TEXT
// =========================
let recognition = null;

if ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window) {
    const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
    recognition = new Rec();
    recognition.lang = "en-US";
    recognition.interimResults = false;
    recognition.onresult = e => {
        if (!chatInput) return;
        chatInput.value = e.results[0][0].transcript;
        sendMessageChat();
    };
}

if (micBtn) {
    micBtn.onclick = () => {
        if (recognition) recognition.start();
        else alert('Speech recognition is not supported in this browser.');
    };
}
