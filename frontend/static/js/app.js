/**
 * TravelMind AI v2 – Enhanced frontend
 * Features: itinerary timeline, booking rail, rich place cards, quick facts
 */

// ─── State ────────────────────────────────────────────────────────
const state = {
  conversationId: null,
  isLoading: false,
  mapsApiKey: window.GOOGLE_MAPS_API_KEY || null,
  isListening: false,      // voice input
  recognition: null,       // SpeechRecognition instance
};

// ─── DOM refs ─────────────────────────────────────────────────────
const chatBody  = document.getElementById('chat-body');
const chatInput = document.getElementById('chat-input');
const sendBtn   = document.getElementById('send-btn');
const convList  = document.getElementById('conversation-list');

// ─── Init ─────────────────────────────────────────────────────────
async function init() {
  await loadConversations();
  autoResizeInput();
  chatInput.addEventListener('keydown', handleKeydown);
  sendBtn.addEventListener('click', sendMessage);
  if (window.GOOGLE_MAPS_API_KEY) state.mapsApiKey = window.GOOGLE_MAPS_API_KEY;
  initVoiceInput();
}

// ─── Sidebar toggle ───────────────────────────────────────────────
function toggleSidebar() {
  const sidebar = document.getElementById('sidebar');
  if (window.innerWidth <= 768) {
    sidebar.classList.toggle('mobile-open');
  } else {
    sidebar.classList.toggle('collapsed');
  }
}

// ─── Auto-resize textarea ─────────────────────────────────────────
function autoResizeInput() {
  chatInput.addEventListener('input', () => {
    chatInput.style.height = 'auto';
    chatInput.style.height = Math.min(chatInput.scrollHeight, 120) + 'px';
  });
}

// ─── Keyboard ─────────────────────────────────────────────────────
function handleKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
}

// ─── Send message ─────────────────────────────────────────────────
async function sendMessage(overrideText) {
  const text = typeof overrideText === 'string' ? overrideText : chatInput.value.trim();
  if (!text || state.isLoading) return;

  const welcome = document.getElementById('welcome-screen');
  if (welcome) welcome.remove();

  appendUserMessage(text);
  chatInput.value = '';
  chatInput.style.height = 'auto';

  const typingId = showTyping();
  setLoading(true);

  try {
    const res = await fetch('/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ conversation_id: state.conversationId, message: text }),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Server error' }));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }

    const data = await res.json();
    state.conversationId = data.conversation_id;
    removeTyping(typingId);
    appendBotResponse(data);
    await loadConversations();

  } catch (err) {
    removeTyping(typingId);
    showToast(err.message || 'Something went wrong', 'error');
  } finally {
    setLoading(false);
    scrollToBottom();
  }
}

// ─── User message ─────────────────────────────────────────────────
function appendUserMessage(text) {
  const row = document.createElement('div');
  row.className = 'message-row user';
  row.innerHTML = `
    <div class="avatar user-av">🧳</div>
    <div class="message-content">
      <div class="bubble user">${escapeHtml(text)}</div>
    </div>`;
  chatBody.appendChild(row);
  scrollToBottom();
}

// ─── Travel Suggestion Chips ──────────────────────────────────────
function buildTravelSuggestions(suggestions) {
  if (!suggestions || suggestions.length === 0) return null;
  const wrap = document.createElement('div');
  wrap.className = 'travel-suggestions';
  const label = document.createElement('div');
  label.className = 'suggestions-label';
  label.textContent = 'Continue planning →';
  wrap.appendChild(label);
  const chips = document.createElement('div');
  chips.className = 'suggestions-chips';
  suggestions.forEach(s => {
    const btn = document.createElement('button');
    btn.className = 'suggestion-chip';
    btn.innerHTML = `<span class="chip-icon">${esc(s.icon)}</span><span>${esc(s.label)}</span>`;
    btn.onclick = () => sendMessage(s.prompt);
    chips.appendChild(btn);
  });
  wrap.appendChild(chips);
  return wrap;
}

// ─── Bot full response ─────────────────────────────────────────────
function appendBotResponse(data) {
  const row = document.createElement('div');
  row.className = 'message-row';

  const content = document.createElement('div');
  content.className = 'message-content';
  content.style.maxWidth = '92%';

  // 1. Text bubble — guard against raw JSON leaking in as the message
  const msgText = (data.message || '').trim();
  const looksLikeJson = msgText.startsWith('{') || msgText.startsWith('[');
  if (msgText && !looksLikeJson) {
    const bubble = document.createElement('div');
    bubble.className = 'bubble bot';
    bubble.innerHTML = formatBotText(msgText);
    content.appendChild(bubble);
  }

  // 2. Quick facts strip (tourist responses)
  if (data.quick_facts) {
    content.appendChild(buildQuickFacts(data.quick_facts));
  }

  // 3. Weather panel
  if (data.weather) {
    content.appendChild(buildWeatherPanel(data.weather));
  }

  // 4. Itinerary timeline (itinerary intent)
  if (data.intent === 'itinerary' && data.itinerary) {
    content.appendChild(buildItineraryTimeline(data.itinerary, data.places || []));
    // Export button after timeline
    if (state.conversationId) {
      content.appendChild(buildExportBar(state.conversationId));
    }
  }

  // 5. Destination comparison panel
  if (data.comparison) {
    content.appendChild(buildComparisonPanel(data.comparison));
  }

  // 6. Budget breakdown panel
  if (data.budget) {
    content.appendChild(buildBudgetPanel(data.budget));
  }

  // 7. Place cards grid
  if (data.places && data.places.length > 0) {
    if (data.intent !== 'itinerary') {
      content.appendChild(buildPlacesGrid(data.places));
    }
  }

  // 8. Booking rail
  if (data.booking) {
    content.appendChild(buildBookingRail(data.booking));
  }

  // 9. Map panel
  if (data.map_preview) {
    content.appendChild(buildMapPanel(data.map_preview));
  }

  // 10. Travel suggestion chips
  if (data.travel_suggestions && data.travel_suggestions.length) {
    const sugg = buildTravelSuggestions(data.travel_suggestions);
    if (sugg) content.appendChild(sugg);
  }

  row.innerHTML = `<div class="avatar bot">🗺️</div>`;
  row.appendChild(content);
  chatBody.appendChild(row);
  scrollToBottom();
}

// ─── Quick Facts Strip ─────────────────────────────────────────────
function buildQuickFacts(qf) {
  const facts = [
    qf.best_season   && { icon: '📅', label: 'Best time', value: qf.best_season },
    qf.language      && { icon: '🗣️', label: 'Language', value: qf.language },
    qf.transport     && { icon: '🚌', label: 'Transport', value: qf.transport },
    qf.currency_tip  && { icon: '💵', label: 'Money', value: qf.currency_tip },
  ].filter(Boolean);

  if (facts.length === 0) return document.createDocumentFragment();

  const strip = document.createElement('div');
  strip.className = 'quick-facts-strip';
  strip.innerHTML = facts.map(f => `
    <div class="qf-item">
      <span class="qf-icon">${f.icon}</span>
      <span class="qf-label">${esc(f.label)}:</span>
      <span>${esc(f.value)}</span>
    </div>`).join('');
  return strip;
}

// ─── Place Cards Grid ──────────────────────────────────────────────
function buildPlacesGrid(places) {
  const grid = document.createElement('div');
  grid.className = 'places-grid';

  places.slice(0, 8).forEach(p => {
    const card = document.createElement('div');
    card.className = 'place-card';

    const starsHtml = p.rating
      ? `<span class="place-tag">⭐ ${p.rating.toFixed(1)}</span>` : '';

    const highlightsHtml = (p.highlights && p.highlights.length)
      ? `<div class="place-highlights">${p.highlights.slice(0,3).map(h => `<span class="highlight-tag">${esc(h)}</span>`).join('')}</div>`
      : '';

    card.innerHTML = `
      <div class="place-card-accent"></div>
      <div class="place-category">${esc(p.category || 'Place')}</div>
      <div class="place-name">${esc(p.name)}</div>
      ${p.address ? `<div class="place-address">📍 ${esc(p.address)}</div>` : ''}
      <div class="place-desc">${esc(p.description || '')}</div>
      ${highlightsHtml}
      <div class="place-meta">
        ${starsHtml}
        ${p.best_time ? `<span class="place-tag">🕐 ${esc(p.best_time)}</span>` : ''}
        ${p.entry_fee ? `<span class="place-tag">🎫 ${esc(p.entry_fee)}</span>` : ''}
        ${p.duration_suggested ? `<span class="place-tag">⏱ ${esc(p.duration_suggested)}</span>` : ''}
      </div>
      <div class="place-actions">
        <button class="btn-place-map" onclick="openInMaps('${esc(p.name)}', '${esc(p.address || '')}')">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none"><path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5c-1.38 0-2.5-1.12-2.5-2.5s1.12-2.5 2.5-2.5 2.5 1.12 2.5 2.5-1.12 2.5-2.5 2.5z" fill="currentColor"/></svg>
          Open in Maps
        </button>
      </div>`;
    grid.appendChild(card);
  });

  return grid;
}

// ─── Itinerary Timeline ────────────────────────────────────────────
function buildItineraryTimeline(itin, places) {
  // Build a name→address lookup from the flat places list for precise Maps links
  const placeAddressMap = {};
  (places || []).forEach(p => {
    if (p.name && p.address) placeAddressMap[p.name.toLowerCase()] = p.address;
  });
  const wrapper = document.createElement('div');
  wrapper.className = 'itinerary-wrapper';

  // Header
  const budgetHtml = itin.estimated_budget
    ? (typeof itin.estimated_budget === 'object'
        ? `<div class="itin-budget-row">
            ${itin.estimated_budget.budget   ? `<div class="itin-budget-card"><div class="budget-tier">Budget</div><div class="budget-amount">${esc(itin.estimated_budget.budget)}</div></div>` : ''}
            ${itin.estimated_budget.mid_range? `<div class="itin-budget-card"><div class="budget-tier">Mid-range</div><div class="budget-amount">${esc(itin.estimated_budget.mid_range)}</div></div>` : ''}
            ${itin.estimated_budget.luxury   ? `<div class="itin-budget-card"><div class="budget-tier">Luxury</div><div class="budget-amount">${esc(itin.estimated_budget.luxury)}</div></div>` : ''}
           </div>`
        : '')
    : '';

  wrapper.innerHTML = `
    <div class="itinerary-header">
      <div class="itin-destination">${esc(itin.destination || 'Your Trip')}</div>
      <div class="itin-meta">
        ${itin.duration ? `<div class="itin-badge">🗓️ ${esc(itin.duration)}</div>` : ''}
        ${itin.total_stops ? `<div class="itin-badge">📍 ${itin.total_stops} stops</div>` : ''}
        ${itin.best_season ? `<div class="itin-badge">🌤️ Best: ${esc(itin.best_season)}</div>` : ''}
        ${itin.recommended_stay ? `<div class="itin-badge">🏨 Stay: ${esc(itin.recommended_stay)}</div>` : ''}
      </div>
      ${budgetHtml}
    </div>`;

  const days = itin.days || [];
  if (days.length === 0) return wrapper;

  // Day tabs
  const tabs = document.createElement('div');
  tabs.className = 'day-tabs';
  days.forEach((day, i) => {
    const btn = document.createElement('button');
    btn.className = 'day-tab' + (i === 0 ? ' active' : '');
    btn.innerHTML = `<span class="day-tab-num">Day ${day.day}</span><span>${esc((day.theme || '').split(' ').slice(0,2).join(' '))}</span>`;
    btn.onclick = () => activateDay(wrapper, i);
    tabs.appendChild(btn);
  });
  wrapper.appendChild(tabs);

  // Day panels
  days.forEach((day, i) => {
    const panel = document.createElement('div');
    panel.className = 'day-panel' + (i === 0 ? ' active' : '');
    panel.dataset.dayIndex = i;

    const scheduleHtml = (day.schedule || []).map(slot => {
      const transportHtml = slot.transport_to_next
        ? `<div class="stop-transport">🚗 ${esc(slot.transport_to_next)}</div>` : '';
      const slotAddress = placeAddressMap[slot.place.toLowerCase()] || itin.destination || '';
      return `
        <div class="timeline-stop" onclick="openInMaps('${esc(slot.place)}', '${esc(slotAddress)}')">
          <div class="stop-time-col">
            <span class="stop-time">${esc(slot.time || '')}</span>
            <div class="stop-dot"></div>
          </div>
          <div class="stop-content">
            <div class="stop-category-badge">${esc(slot.category || 'Stop')}</div>
            <div class="stop-place-name">${esc(slot.place)}</div>
            <div class="stop-activity">${esc(slot.activity || '')}</div>
            ${slotAddress ? `<div class="stop-address">📍 ${esc(slotAddress)}</div>` : ''}
            <div class="stop-meta">
              ${slot.duration ? `<span class="stop-pill">⏱ ${esc(slot.duration)}</span>` : ''}
              ${slot.entry_fee ? `<span class="stop-pill">🎫 ${esc(slot.entry_fee)}</span>` : ''}
              ${slot.tips ? `<span class="stop-pill">💡 ${esc(slot.tips)}</span>` : ''}
            </div>
            ${transportHtml}
          </div>
        </div>`;
    }).join('');

    const mealsHtml = day.meals ? `
      <div class="day-meals">
        ${day.meals.breakfast ? `<div class="meal-card"><div class="meal-type">☀️ Breakfast</div><div class="meal-text">${esc(day.meals.breakfast)}</div></div>` : ''}
        ${day.meals.lunch     ? `<div class="meal-card"><div class="meal-type">🥗 Lunch</div><div class="meal-text">${esc(day.meals.lunch)}</div></div>` : ''}
        ${day.meals.dinner    ? `<div class="meal-card"><div class="meal-type">🌙 Dinner</div><div class="meal-text">${esc(day.meals.dinner)}</div></div>` : ''}
      </div>` : '';

    panel.innerHTML = `
      <div class="day-theme">${esc(day.theme || '')}</div>
      ${day.summary ? `<div class="day-summary">${esc(day.summary)}</div>` : ''}
      <div class="timeline">${scheduleHtml}</div>
      ${mealsHtml}`;

    wrapper.appendChild(panel);
  });

  // Travel tips
  if (itin.travel_tips && itin.travel_tips.length) {
    const tipsEl = document.createElement('div');
    tipsEl.className = 'travel-tips-section';
    tipsEl.innerHTML = `
      <div class="tips-title">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none"><path d="M12 2a10 10 0 100 20A10 10 0 0012 2zm0 5v6m0 3v1" stroke="var(--sage)" stroke-width="2" stroke-linecap="round"/></svg>
        Travel Tips
      </div>
      <ul class="tips-list">
        ${itin.travel_tips.map(t => `<li>${esc(t)}</li>`).join('')}
      </ul>`;
    wrapper.appendChild(tipsEl);
  }

  // Getting there
  if (itin.getting_there) {
    const gEl = document.createElement('div');
    gEl.className = 'getting-there';
    gEl.innerHTML = `<span class="getting-there-icon">🚆</span><span>${esc(itin.getting_there)}</span>`;
    wrapper.appendChild(gEl);
  }

  return wrapper;
}

function activateDay(wrapper, idx) {
  wrapper.querySelectorAll('.day-tab').forEach((t, i) => t.classList.toggle('active', i === idx));
  wrapper.querySelectorAll('.day-panel').forEach((p, i) => p.classList.toggle('active', i === idx));
}

// ─── Booking Rail ─────────────────────────────────────────────────
function buildBookingRail(booking) {
  const dest = booking.destination_search || '';
  const area = booking.hotel_area || dest;
  const airport = booking.nearest_airport || '';
  const railway = booking.nearest_railway || dest;

  // Build deep links
  const encodedDest = encodeURIComponent(dest);
  const encodedArea = encodeURIComponent(area);

  const buttons = [
    {
      cls: 'bb-flight',
      icon: '✈️',
      label: 'Flights',
      desc: airport || 'Search flights',
      url: `https://www.makemytrip.com/flights/`,
    },
    {
      cls: 'bb-hotel',
      icon: '🏨',
      label: 'Hotels',
      desc: area || 'Find stays',
      url: `https://www.booking.com/search.html?ss=${encodedArea}`,
    },
    {
      cls: 'bb-train',
      icon: '🚆',
      label: 'Trains',
      desc: railway || 'Book rail',
      url: `https://www.irctc.co.in/nget/train-search`,
    },
    {
      cls: 'bb-bus',
      icon: '🚌',
      label: 'Buses',
      desc: dest || 'State buses',
      url: `https://www.redbus.in/bus-tickets/${encodedDest.toLowerCase().replace(/%20/g, '-')}`,
    },
    {
      cls: 'bb-cab',
      icon: '🚕',
      label: 'Cab / Auto',
      desc: 'Local transfers',
      url: `https://www.olacabs.com/`,
    },
    {
      cls: 'bb-holiday',
      icon: '🌴',
      label: 'Packages',
      desc: dest || 'Holiday deals',
      url: `https://www.makemytrip.com/holidays-india/`,
    },
  ];

  const rail = document.createElement('div');
  rail.className = 'booking-rail';
  rail.innerHTML = `
    <div class="booking-rail-header">
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none"><path d="M20 12V22H4V12M22 7H2v5h20V7zM12 22V7M12 7H7.5a2.5 2.5 0 010-5C11 2 12 7 12 7zM12 7h4.5a2.5 2.5 0 000-5C13 2 12 7 12 7z" stroke="var(--amber)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>
      <span class="booking-rail-title">Book Your Trip</span>
      <span class="booking-rail-sub">${esc(dest) || 'South India'}</span>
    </div>
    <div class="booking-buttons">
      ${buttons.map(b => `
        <a href="${b.url}" target="_blank" rel="noopener noreferrer" class="booking-btn ${b.cls}">
          <div class="booking-btn-icon">${b.icon}</div>
          <div class="booking-btn-label">${b.label}</div>
          <div class="booking-btn-desc">${esc(b.desc.substring(0, 24))}</div>
        </a>`).join('')}
    </div>`;

  return rail;
}

// ─── Map Panel ─────────────────────────────────────────────────────
function buildMapPanel(mapData) {
  const panel = document.createElement('div');
  panel.className = 'map-panel';
  const markerCount = mapData.markers ? mapData.markers.length : 0;

  panel.innerHTML = `
    <div class="map-panel-header">
      <span class="map-icon">📍</span>
      <span class="map-panel-title">Interactive Map</span>
      <span style="margin-left:auto;font-size:11px">${markerCount} location${markerCount !== 1 ? 's' : ''}</span>
    </div>
    <div class="map-iframe-wrapper">${buildMapContent(mapData)}</div>
    ${buildMarkerChips(mapData.markers)}`;

  return panel;
}

function buildMapContent(mapData) {
  const apiKey = state.mapsApiKey || '';
  const center = mapData.center || { lat: 13.0827, lng: 80.2707 };
  const zoom   = mapData.zoom || 13;

  if (!apiKey) {
    const mapsUrl = `https://www.google.com/maps/@${center.lat},${center.lng},${zoom}z`;
    return `
      <div class="map-placeholder">
        <div style="font-size:36px">🗺️</div>
        <div>Map preview needs Google Maps API key</div>
        <a href="${mapsUrl}" target="_blank" style="color:var(--coral);font-size:12px;text-decoration:underline;">
          Open in Google Maps ↗
        </a>
      </div>`;
  }

  if (mapData.markers && mapData.markers.length > 0) {
    let embedUrl;
    if (mapData.markers.length === 1) {
      embedUrl = `https://www.google.com/maps/embed/v1/place?key=${apiKey}&q=${encodeURIComponent(mapData.markers[0].name)}&zoom=${zoom}`;
    } else {
      const query = mapData.markers.map(m => m.name).join(' OR ');
      embedUrl = `https://www.google.com/maps/embed/v1/search?key=${apiKey}&q=${encodeURIComponent(query)}&zoom=${zoom}&center=${center.lat},${center.lng}`;
    }
    return `<iframe src="${embedUrl}" allowfullscreen loading="lazy" referrerpolicy="no-referrer-when-downgrade"></iframe>`;
  }

  const embedUrl = `https://www.google.com/maps/embed/v1/view?key=${apiKey}&center=${center.lat},${center.lng}&zoom=${zoom}`;
  return `<iframe src="${embedUrl}" allowfullscreen loading="lazy"></iframe>`;
}

function buildMarkerChips(markers) {
  if (!markers || markers.length === 0) return '';
  const chips = markers.slice(0, 10).map(m =>
    `<span class="map-marker-chip" onclick="openInMaps('${esc(m.name)}', '${esc(m.address || '')}')">📍 ${esc(m.name)}</span>`
  ).join('');
  return `<div class="map-controls">${chips}</div>`;
}

// ─── Helpers ──────────────────────────────────────────────────────
function openInMaps(name, address) {
  // Build the most specific query possible so Maps finds the exact place
  const parts = [name, address].filter(Boolean).map(s => s.trim()).filter(s => s.length > 0);
  const query = parts.join(', ');
  window.open(`https://www.google.com/maps/search/${encodeURIComponent(query)}`, '_blank');
}

function showTyping() {
  const id = 'typing-' + Date.now();
  const row = document.createElement('div');
  row.className = 'message-row'; row.id = id;
  row.innerHTML = `
    <div class="avatar bot">🗺️</div>
    <div class="message-content">
      <div class="bubble bot" style="padding:12px 16px">
        <div class="typing-indicator"><span></span><span></span><span></span></div>
      </div>
    </div>`;
  chatBody.appendChild(row);
  scrollToBottom();
  return id;
}

function removeTyping(id) {
  const el = document.getElementById(id);
  if (el) el.remove();
}

function setLoading(val) {
  state.isLoading = val;
  sendBtn.disabled = val;
  chatInput.disabled = val;
}

function scrollToBottom() {
  chatBody.scrollTo({ top: chatBody.scrollHeight, behavior: 'smooth' });
}

function escapeHtml(str) {
  return String(str || '')
    .replace(/&/g,'&amp;').replace(/</g,'&lt;')
    .replace(/>/g,'&gt;').replace(/"/g,'&quot;')
    .replace(/'/g,'&#039;');
}
function esc(s) { return escapeHtml(s); }

function formatBotText(text) {
  // Process line by line for block-level elements, then inline
  const lines = text.split('\n');
  const out = [];
  let inList = false;
  let listType = null;

  const flushList = () => {
    if (inList) { out.push(listType === 'ul' ? '</ul>' : '</ol>'); inList = false; listType = null; }
  };

  lines.forEach(raw => {
    const line = raw.trimEnd();

    // Blank line → close list, add spacer
    if (!line.trim()) {
      flushList();
      out.push('<div style="height:6px"></div>');
      return;
    }

    // ### Heading 3
    if (/^###\s+/.test(line)) {
      flushList();
      out.push(`<div class="msg-h3">${inlineFormat(line.replace(/^###\s+/, ''))}</div>`);
      return;
    }
    // ## Heading 2
    if (/^##\s+/.test(line)) {
      flushList();
      out.push(`<div class="msg-h2">${inlineFormat(line.replace(/^##\s+/, ''))}</div>`);
      return;
    }
    // # Heading 1
    if (/^#\s+/.test(line)) {
      flushList();
      out.push(`<div class="msg-h1">${inlineFormat(line.replace(/^#\s+/, ''))}</div>`);
      return;
    }

    // Horizontal rule
    if (/^---+$/.test(line.trim())) {
      flushList();
      out.push('<hr class="msg-hr">');
      return;
    }

    // Numbered list item: "1. text"
    const numMatch = line.match(/^(\d+)\.\s+(.*)/);
    if (numMatch) {
      if (!inList || listType !== 'ol') { flushList(); out.push('<ol class="msg-ol">'); inList = true; listType = 'ol'; }
      out.push(`<li>${inlineFormat(numMatch[2])}</li>`);
      return;
    }

    // Bullet list item: "- text" or "* text" or "• text"
    const bulletMatch = line.match(/^[-*•]\s+(.*)/);
    if (bulletMatch) {
      if (!inList || listType !== 'ul') { flushList(); out.push('<ul class="msg-ul">'); inList = true; listType = 'ul'; }
      out.push(`<li>${inlineFormat(bulletMatch[1])}</li>`);
      return;
    }

    // Regular paragraph line
    flushList();
    out.push(`<p class="msg-p">${inlineFormat(line)}</p>`);
  });

  flushList();
  return out.join('');
}

function inlineFormat(text) {
  return esc(text)
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.*?)\*/g, '<em>$1</em>')
    .replace(/`(.*?)`/g, '<code class="msg-code">$1</code>');
}

function showToast(msg, type = 'info') {
  const t = document.createElement('div');
  t.className = `toast ${type}`; t.textContent = msg;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 4500);
}

// ─── Conversations ────────────────────────────────────────────────
async function loadConversations() {
  try {
    const res = await fetch('/conversations');
    const data = await res.json();
    renderConversations(data);
  } catch { /* ignore */ }
}

function renderConversations(convs) {
  convList.innerHTML = '';
  if (!convs.length) {
    convList.innerHTML = '<div class="conv-empty">No conversations yet</div>';
    return;
  }
  convs.forEach(c => {
    const item = document.createElement('div');
    item.className = `conv-item ${c.id === state.conversationId ? 'active' : ''}`;
    item.dataset.convId = c.id;
    item.innerHTML = `
      <span class="conv-icon">✈️</span>
      <span class="conv-title" style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(c.title)}</span>
      <button class="conv-delete-btn" title="Delete conversation" onclick="deleteConversation(event, '${esc(c.id)}')">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none">
          <path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
      </button>`;
    item.addEventListener('click', (e) => {
      if (!e.target.closest('.conv-delete-btn')) loadConversation(c.id);
    });
    convList.appendChild(item);
  });
}

async function loadConversation(id) {
  state.conversationId = id;
  chatBody.innerHTML = '';

  // Mark active in sidebar
  document.querySelectorAll('.conv-item').forEach(el => el.classList.remove('active'));
  const clickedItem = event?.target?.closest?.('.conv-item');
  if (clickedItem) clickedItem.classList.add('active');

  // Show loading skeleton
  chatBody.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:center;height:100%;gap:10px;color:var(--text-dim);font-size:13px;">
      <div class="typing-indicator"><span></span><span></span><span></span></div>
      Loading conversation…
    </div>`;

  try {
    const res = await fetch(`/conversations/${id}/messages`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const messages = await res.json();

    chatBody.innerHTML = '';

    messages.forEach(msg => {
      if (msg.role === 'user') {
        appendUserMessage(msg.content);
      } else if (msg.role === 'assistant') {
        const fr = msg.full_response || {};
        // Merge content as message if full_response.message is missing
        if (!fr.message) fr.message = msg.content;
        appendBotResponse(fr);
      }
    });

    scrollToBottom();
  } catch (err) {
    chatBody.innerHTML = '';
    showToast('Could not load conversation: ' + err.message, 'error');
  }
}

async function deleteConversation(e, id) {
  e.stopPropagation();
  if (!confirm('Delete this conversation?')) return;
  try {
    const res = await fetch(`/conversations/${id}`, { method: 'DELETE' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    if (state.conversationId === id) newChat();
    await loadConversations();
  } catch (err) {
    showToast('Could not delete conversation: ' + err.message, 'error');
  }
}

async function deleteCurrentConversation() {
  if (!state.conversationId) return;
  if (!confirm('Delete this conversation?')) return;
  try {
    const res = await fetch(`/conversations/${state.conversationId}`, { method: 'DELETE' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    newChat();
    await loadConversations();
  } catch (err) {
    showToast('Could not delete conversation: ' + err.message, 'error');
  }
}

function newChat() {
  state.conversationId = null;
  chatBody.innerHTML = '';
  chatBody.innerHTML = welcomeHTML();
  document.querySelectorAll('.conv-item').forEach(el => el.classList.remove('active'));
}

function sendSuggestion(text) { sendMessage(text); }

// ─── Welcome HTML ─────────────────────────────────────────────────
function welcomeHTML() {
  const chips = [
    ['🏖️', 'Best beaches near Chennai for a day trip'],
    ['🗓️', 'One-day itinerary for Pondicherry'],
    ['🛕', 'Top temples in Madurai to visit'],
    ['🌅', 'Best sunset spots in Ooty'],
    ['🍜', 'Best restaurants near Marina Beach Chennai'],
    ['🚗', 'Weekend trip plan from Chennai'],
  ];
  return `
    <div class="welcome-screen" id="welcome-screen">
      <div class="welcome-compass">
        <svg width="56" height="56" viewBox="0 0 24 24" fill="none">
          <circle cx="12" cy="12" r="10" stroke="var(--coral)" stroke-width="1.5"/>
          <path d="M12 2v2M12 20v2M2 12h2M20 12h2" stroke="var(--coral)" stroke-width="1.5" stroke-linecap="round"/>
          <path d="M14.5 9.5L10 14l-2.5-2.5L12 7l2.5 2.5z" fill="var(--coral)" opacity="0.8"/>
        </svg>
      </div>
      <div class="welcome-title">Plan your next adventure</div>
      <div class="welcome-subtitle">
        Ask me for detailed itineraries, hidden gems, hotel picks, restaurant recommendations,
        and direct booking links — across Tamil Nadu, Kerala, Karnataka &amp; beyond.
      </div>
      <div class="welcome-chips">
        ${chips.map(([icon, q]) => `<div class="welcome-chip" onclick="sendSuggestion('${esc(q)}')">${icon} ${esc(q.split(' ').slice(0,4).join(' '))}…</div>`).join('')}
      </div>
    </div>`;
}

// ─── 🌦️ Weather Panel ─────────────────────────────────────────────
function buildWeatherPanel(w) {
  const cur = w.current || {};
  const forecast = w.forecast || [];
  const suitColor = w.suit_color === 'sage' ? 'var(--sage)' :
                    w.suit_color === 'amber' ? 'var(--amber)' : 'var(--coral)';

  const forecastHtml = forecast.slice(0, 7).map(f => {
    const d = new Date(f.date);
    const dayName = d.toLocaleDateString('en-IN', { weekday: 'short' });
    return `
      <div class="wf-day">
        <div class="wf-day-name">${esc(dayName)}</div>
        <div class="wf-icon">${f.icon}</div>
        <div class="wf-hi">${f.hi !== null ? f.hi + '°' : '—'}</div>
        <div class="wf-lo">${f.lo !== null ? f.lo + '°' : '—'}</div>
        ${f.rain_mm > 0 ? `<div class="wf-rain">💧 ${f.rain_mm}mm</div>` : '<div class="wf-rain"></div>'}
      </div>`;
  }).join('');

  const panel = document.createElement('div');
  panel.className = 'weather-panel';
  panel.innerHTML = `
    <div class="weather-header">
      <span class="weather-icon-main">${cur.icon || '🌡️'}</span>
      <div class="weather-main">
        <div class="weather-dest">${esc(w.destination || '')}</div>
        <div class="weather-condition">${esc(cur.condition || '')}</div>
      </div>
      <div class="weather-temp">${cur.temp_c !== null && cur.temp_c !== undefined ? cur.temp_c + '°C' : '—'}</div>
    </div>
    <div class="weather-stats">
      ${cur.feels_c !== null && cur.feels_c !== undefined ? `<div class="wstat"><span class="wstat-label">Feels like</span><span>${cur.feels_c}°C</span></div>` : ''}
      ${cur.humidity ? `<div class="wstat"><span class="wstat-label">Humidity</span><span>${cur.humidity}%</span></div>` : ''}
      ${cur.wind_kph ? `<div class="wstat"><span class="wstat-label">Wind</span><span>${cur.wind_kph} km/h</span></div>` : ''}
      ${cur.precip_mm !== undefined ? `<div class="wstat"><span class="wstat-label">Precip.</span><span>${cur.precip_mm} mm</span></div>` : ''}
    </div>
    <div class="weather-suitability">
      <span class="suit-label">Travel suitability:</span>
      <span class="suit-badge" style="color:${suitColor};border-color:${suitColor}">${esc(w.suitability || '')}</span>
      <div class="suit-bar"><div class="suit-fill" style="width:${w.suitability_score || 0}%;background:${suitColor}"></div></div>
    </div>
    <div class="weather-forecast">${forecastHtml}</div>
    ${w.monthly_tip ? `<div class="weather-tip">💡 ${esc(w.monthly_tip)}</div>` : ''}`;
  return panel;
}

// ─── 💱 Budget Panel ──────────────────────────────────────────────
function buildBudgetPanel(b) {
  if (!b || !b.tiers) return document.createDocumentFragment();

  const tiers = b.tiers;
  const tierKeys = ['budget', 'mid_range', 'luxury'];
  const tierColors = { budget: 'var(--sage)', mid_range: 'var(--amber)', luxury: 'var(--coral)' };

  let activeTier = 'mid_range';

  const panel = document.createElement('div');
  panel.className = 'budget-panel';

  // Tier tabs
  const tabsHtml = tierKeys.map(k => {
    const t = tiers[k];
    if (!t) return '';
    return `<button class="budget-tab ${k === activeTier ? 'active' : ''}" data-tier="${k}" style="--tier-color:${tierColors[k]}">
      ${esc(t.label || k)}<div class="budget-tab-total">₹${(t.total_per_day || 0).toLocaleString('en-IN')}/day</div>
    </button>`;
  }).join('');

  panel.innerHTML = `
    <div class="budget-header">
      <span class="budget-icon">💱</span>
      <div>
        <div class="budget-title">Trip Budget Estimator</div>
        <div class="budget-sub">${esc(b.destination || '')} · ${b.num_days || 3} days</div>
      </div>
    </div>
    ${b.summary ? `<div class="budget-summary">${esc(b.summary)}</div>` : ''}
    <div class="budget-tabs">${tabsHtml}</div>
    <div class="budget-breakdown" id="budget-breakdown-${Date.now()}"></div>
    ${b.money_tips && b.money_tips.length ? `
      <div class="budget-tips">
        <div class="btips-title">💡 Money-saving tips</div>
        <ul>${b.money_tips.map(t => `<li>${esc(t)}</li>`).join('')}</ul>
      </div>` : ''}
    ${b.best_value_picks && b.best_value_picks.length ? `
      <div class="budget-picks">
        <div class="btips-title">⭐ Best value picks</div>
        ${b.best_value_picks.map(p => `<div class="bpick"><b>${esc(p.name)}</b> — ${esc(p.why)}</div>`).join('')}
      </div>` : ''}`;

  // Render breakdown for active tier
  const breakdownEl = panel.querySelector('.budget-breakdown');
  function renderTier(key) {
    const t = tiers[key];
    if (!t) return;
    const color = tierColors[key];
    const cats = (t.categories || []).map(c => `
      <div class="bcat-row">
        <span class="bcat-icon">${c.icon || ''}</span>
        <span class="bcat-name">${esc(c.name)}</span>
        <span class="bcat-note">${esc(c.note || '')}</span>
        <span class="bcat-amount" style="color:${color}">₹${(c.amount || 0).toLocaleString('en-IN')}</span>
      </div>`).join('');
    breakdownEl.innerHTML = `
      ${cats}
      <div class="bcat-total" style="border-color:${color}">
        <span>Total (${b.num_days || 3} days)</span>
        <span style="color:${color}">₹${(t.total_trip || 0).toLocaleString('en-IN')}</span>
      </div>`;
  }
  renderTier(activeTier);

  // Tab switching
  panel.querySelectorAll('.budget-tab').forEach(btn => {
    btn.addEventListener('click', () => {
      panel.querySelectorAll('.budget-tab').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      renderTier(btn.dataset.tier);
    });
  });

  return panel;
}

// ─── 🔎 Comparison Panel ──────────────────────────────────────────
function buildComparisonPanel(cmp) {
  if (!cmp) return document.createDocumentFragment();

  const dims = cmp.dimensions || [];
  const scoreA = cmp.score_a || 0;
  const scoreB = cmp.score_b || 0;
  const winner = scoreA >= scoreB ? 'a' : 'b';

  const dimsHtml = dims.map(d => {
    const winA = d.winner === 'A';
    const winB = d.winner === 'B';
    const isTie = d.winner === 'tie' || (!winA && !winB);
    return `
      <div class="cmp-row">
        <div class="cmp-cell cmp-a ${winA ? 'cmp-winner' : ''}">${esc(d.a || '')}</div>
        <div class="cmp-dim-label"><span class="cmp-dim-icon">${d.icon || ''}</span><span>${esc(d.name)}</span></div>
        <div class="cmp-cell cmp-b ${winB ? 'cmp-winner' : ''}">${esc(d.b || '')}</div>
      </div>`;
  }).join('');

  const qp = cmp.quick_picks || {};
  const quickPicksHtml = Object.entries(qp).map(([k, v]) =>
    `<div class="qpick-row"><span class="qpick-label">${k.replace(/_/g,' ')}</span><span>${esc(v)}</span></div>`
  ).join('');

  const panel = document.createElement('div');
  panel.className = 'comparison-panel';
  panel.innerHTML = `
    <div class="cmp-header">
      <div class="cmp-dest-card ${winner === 'a' ? 'cmp-lead' : ''}">
        <div class="cmp-dest-name">${esc(cmp.dest_a || 'A')}</div>
        <div class="cmp-score-bar"><div class="cmp-score-fill" style="width:${scoreA}%"></div></div>
        <div class="cmp-score-num">${scoreA}/100</div>
      </div>
      <div class="cmp-vs">VS</div>
      <div class="cmp-dest-card ${winner === 'b' ? 'cmp-lead' : ''}">
        <div class="cmp-dest-name">${esc(cmp.dest_b || 'B')}</div>
        <div class="cmp-score-bar"><div class="cmp-score-fill" style="width:${scoreB}%"></div></div>
        <div class="cmp-score-num">${scoreB}/100</div>
      </div>
    </div>
    ${cmp.verdict ? `<div class="cmp-verdict">${esc(cmp.verdict)}</div>` : ''}
    <div class="cmp-col-labels">
      <div>${esc(cmp.dest_a || 'A')}</div>
      <div></div>
      <div>${esc(cmp.dest_b || 'B')}</div>
    </div>
    <div class="cmp-dimensions">${dimsHtml}</div>
    ${quickPicksHtml ? `
      <div class="cmp-quick-picks">
        <div class="cmp-qp-title">🎯 Who should go where?</div>
        ${quickPicksHtml}
      </div>` : ''}`;
  return panel;
}

// ─── 📤 Export Bar ────────────────────────────────────────────────
function buildExportBar(convId) {
  const bar = document.createElement('div');
  bar.className = 'export-bar';
  bar.innerHTML = `
    <span class="export-label">📤 Export Itinerary</span>
    <a class="export-btn" href="/conversations/${encodeURIComponent(convId)}/export?fmt=text" download>
      📄 Text (.txt)
    </a>
    <a class="export-btn" href="/conversations/${encodeURIComponent(convId)}/export?fmt=html" download>
      🌐 HTML
    </a>
    <button class="export-btn" onclick="copyItineraryText('${encodeURIComponent(convId)}')">
      📋 Copy
    </button>`;
  return bar;
}

async function copyItineraryText(convId) {
  try {
    const res = await fetch(`/conversations/${decodeURIComponent(convId)}/export?fmt=text`);
    const text = await res.text();
    await navigator.clipboard.writeText(text);
    showToast('Itinerary copied to clipboard!', 'info');
  } catch {
    showToast('Could not copy itinerary', 'error');
  }
}

// ─── 🗣️ Voice Input ───────────────────────────────────────────────
function initVoiceInput() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) return; // browser doesn't support it

  // Add mic button to input row
  const inputRow = document.querySelector('.input-row');
  const micBtn = document.createElement('button');
  micBtn.id = 'mic-btn';
  micBtn.title = 'Speak your query';
  micBtn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none">
    <rect x="9" y="2" width="6" height="12" rx="3" stroke="currentColor" stroke-width="1.8"/>
    <path d="M5 10a7 7 0 0014 0M12 19v3M9 22h6" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>
  </svg>`;
  // Insert before the send button
  inputRow.insertBefore(micBtn, document.getElementById('send-btn'));

  const recognition = new SpeechRecognition();
  recognition.lang = 'en-IN';
  recognition.continuous = false;
  recognition.interimResults = true;
  state.recognition = recognition;

  let finalTranscript = '';

  recognition.onstart = () => {
    state.isListening = true;
    micBtn.classList.add('listening');
    micBtn.title = 'Listening… click to stop';
    finalTranscript = '';
  };

  recognition.onresult = (event) => {
    let interim = '';
    finalTranscript = '';
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const t = event.results[i][0].transcript;
      if (event.results[i].isFinal) finalTranscript += t;
      else interim += t;
    }
    chatInput.value = finalTranscript || interim;
    chatInput.style.height = 'auto';
    chatInput.style.height = Math.min(chatInput.scrollHeight, 120) + 'px';
  };

  recognition.onend = () => {
    state.isListening = false;
    micBtn.classList.remove('listening');
    micBtn.title = 'Speak your query';
    if (finalTranscript.trim()) {
      setTimeout(() => sendMessage(), 300);
    }
  };

  recognition.onerror = (e) => {
    state.isListening = false;
    micBtn.classList.remove('listening');
    if (e.error !== 'no-speech') {
      showToast('Voice error: ' + e.error, 'error');
    }
  };

  micBtn.addEventListener('click', () => {
    if (state.isListening) {
      recognition.stop();
    } else {
      chatInput.value = '';
      recognition.start();
    }
  });
}

// ─── Boot ─────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', init);