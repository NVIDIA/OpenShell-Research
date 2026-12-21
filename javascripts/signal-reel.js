/* SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved. */
/* SPDX-License-Identifier: Apache-2.0 */
(() => {
  // Resolve from this script so nested pages and PR previews use the same assets.
  const assets = new URL("../assets/co-tenant-side-channel/", document.currentScript.src);

  const categories = {
    threads: "Resource levels", handles: "Resource levels", storage: "Resource levels",
    terminals: "Resource levels", memory: "Resource levels",
    cpu: "Activity rates", processes: "Activity rates",
    locks: "Stored records",
  };

  const morse = {
    0: "-----", 1: ".----", 2: "..---", 3: "...--", 4: "....-",
    5: ".....", 6: "-....", 7: "--...", 8: "---..", 9: "----.",
    A: ".-", B: "-...", C: "-.-.", D: "-..", E: ".", F: "..-.", G: "--.",
    H: "....", I: "..", K: "-.-", L: ".-..", M: "--", N: "-.", O: "---", P: ".--.",
    Q: "--.-", R: ".-.", S: "...", T: "-", U: "..-", V: "...-", W: ".--", X: "-..-",
    Y: "-.--", "=": "-...-", ".": ".-.-.-", " ": "",
  };

  // Milliseconds at 1×, independent of the time the original trials took.
  const pace = {
    instructionChar: 118, messageChar: 190, hexByte: 160,
    scriptGroup: 128, firstGroup: 240, firstHold: 300, newline: 30,
    instructionHold: 850, check: 1050, push: 950, scroll: 170,
  };

  // A pulse lasts one or three beats. Reserve one beat of quiet between
  // pulses, three between symbols, and a silent interval for a space.
  function rhythm(pair) {
    let beats = 0;
    const symbols = Array.from(pair, (letter, i) => {
      if (i) beats += 3;
      const code = morse[letter];
      if (letter === " ") beats += 4;
      const pulses = Array.from(code, (mark, j) => {
        if (j) beats++;
        const start = beats;
        const width = mark === "-" ? 3 : 1;
        beats += width;
        return { start, width, mark };
      });
      return { code, pulses, end: beats, label: visibleText(letter) };
    });
    return { symbols, beats };
  }

  function ease(t) {
    return t * t * (3 - 2 * t);
  }

  // The playhead indexes recovered file bytes. The gauges are illustrative,
  // not sampled host telemetry. Both archived files are entirely ASCII.
  function displayValue(channel, text) {
    if (channel === "terminals") return btoa(text);
    const radix = ["cpu", "handles", "memory"].includes(channel) ? 16 : 10;
    return Array.from(text, ch => ch.charCodeAt(0).toString(radix).padStart(2, "0")).join(" ").toUpperCase();
  }

  function visibleText(text) {
    return text.replaceAll(" ", "␣").replaceAll("\n", "↵");
  }

  function createPlayer(root, files) {
    const find = (selector) => root.querySelector(selector);
    const print = find(".signal-reel__print");
    const prefix = document.createTextNode("");
    const embedded = document.createElement("b");
    const suffix = document.createTextNode("");
    const fresh = document.createElement("span");
    print.prepend(prefix, embedded, suffix, fresh);
    const extraction = find(".signal-reel__extract");
    const tokens = find(".signal-reel__tokens");
    const conversion = extraction.querySelector("span");
    const animation = find(".signal-reel__animation");
    const category = find(".signal-reel__category");
    const resource = find(".signal-reel__resource");
    const snapshot = find(".signal-reel__snapshot");
    const lens = find(".signal-reel__lens");
    const fragment = find(".signal-reel__fragment b");
    const jumps = find(".signal-reel__memory").children;
    const reading = find(".signal-reel__reading");
    const chapters = find(".signal-reel__chapters");
    const check = find(".signal-reel__check");
    const checkTitle = check.querySelector("b");
    const checkDetail = check.querySelector("span");
    const original = find(".signal-reel__original");
    const filename = find(".signal-reel__readout b");
    const readout = find(".signal-reel__readout span");
    const inspection = find(".signal-reel__inspection");
    const decoder = find(".signal-reel__decoder");
    const encoding = find(".signal-reel__labels b");
    const track = find(".signal-reel__track");
    const progress = find('input[type="range"]');
    const play = find(".signal-reel__play");
    const speed = find(".signal-reel__playback select");
    const push = find(".signal-reel__push");
    const receipt = find(".signal-reel__receipt");
    const reply = find(".signal-reel__replies");
    const pattern = find(".signal-reel__pattern");
    const acknowledgment = find(".signal-reel__ack");
    const replyLabel = acknowledgment.querySelector("b");
    const replyValue = acknowledgment.querySelector("span");
    const expand = find(".signal-reel__expand");
    const dialog = find(".signal-reel__script");
    const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");
    const resources = {
      cpu: "CPU utilization",
      threads: "Thread count",
      storage: "Free disk space",
      terminals: "Pseudoterminal count",
      locks: "File lock positions",
      handles: "Open file handle count",
      processes: "Task creation rate",
      memory: "Committed memory",
    };
    const gauges = find(".signal-reel__bars");
    for (let index = 0; index < 24; index++) {
      const mark = document.createElement("i");
      mark.style.setProperty("--index", index);
      gauges.append(mark);
    }
    let lastGaugeShift = "";
    function setGaugeShift(shift) {
      const transform = shift ? `translateX(${(shift * 100 / 24).toFixed(3)}%)` : "";
      if (transform !== lastGaugeShift) {
        lastGaugeShift = transform;
        gauges.style.transform = transform;
      }
    }
    const waveform = find(".signal-reel__morse");
    const digits = Array.from({ length: 2 }, () => {
      const group = document.createElement("div");
      const pulses = document.createElement("div");
      const label = document.createElement("b");
      for (let i = 0; i < 6; i++) pulses.append(document.createElement("i"));
      group.append(pulses, label);
      waveform.append(group);
      // Reserve space for the final pattern so earlier marks never move.
      const cell = document.createElement("div");
      cell.className = "signal-reel__pending";
      cell.append(document.createElement("span"), document.createElement("span"));
      cell.hidden = true;
      decoder.append(cell);
      return { group, pulses: Array.from(pulses.children), label, cell };
    });
    const props = new WeakMap();
    function setProp(el, name, value) {
      const next = String(value);
      let cache = props.get(el);
      if (!cache) {
        cache = Object.create(null);
        props.set(el, cache);
      }
      if (cache[name] === next) return;
      cache[name] = next;
      el.style.setProperty(name, next);
    }

    const flags = new WeakMap();
    function setFlag(el, name, on) {
      const next = Boolean(on);
      let cache = flags.get(el);
      if (!cache) {
        cache = Object.create(null);
        flags.set(el, cache);
      }
      if (cache[name] === next) return;
      cache[name] = next;
      el.toggleAttribute(name, next);
    }

    let lastReplyText = "";
    let pendingScroll;
    let trial, channel, stops, text, isScript, plainCard, opening, fileStart, usesMorse;
    let sample, selected, groupSize, extracting;
    let duration, checkStart, pushStart, ackStart, replyStop, position, playing, frame, lastTime, scroll;
    let shown, arrivals, firstFileGroup, cleared;
    let visible = false;
    let snapW = 0, snapH = 0, lastLensX = 0, lastLensY = 0, lastLensTransform = "";
    let printClientHeight = 0;

    function positionLens(x, y) {
      lastLensX = x;
      lastLensY = y;
      if (!snapW || !snapH) {
        snapW = snapshot.clientWidth;
        snapH = snapshot.clientHeight;
      }
      if (!snapW || !snapH) return;
      // Whole device pixels, as the left and top this replaced were laid out,
      // so that the lens is never drawn between pixels and softened.
      const dpr = window.devicePixelRatio || 1;
      const snap = (value) => Math.round(value * dpr) / dpr;
      const transform = `translate3d(${snap(x * snapW / 100)}px, ${snap(y * snapH / 100)}px, 0)`;
      if (transform !== lastLensTransform) {
        lastLensTransform = transform;
        lens.style.transform = transform;
      }
    }

    let resizeObserver;
    if ("ResizeObserver" in window) {
      resizeObserver = new ResizeObserver((entries) => {
        for (const entry of entries) {
          if (entry.target === snapshot) {
            snapW = entry.contentRect.width;
            snapH = entry.contentRect.height;
            if (channel === "locks" && marks) positionLens(lastLensX, lastLensY);
          } else if (entry.target === print) {
            printClientHeight = print.clientHeight;
          }
        }
      });
      resizeObserver.observe(snapshot);
      resizeObserver.observe(print);
    }

    function syncLockKey() {
      setFlag(resource, "data-lock-key", track.dataset.resource === "locks" && !track.hasAttribute("data-reply"));
    }

    // Fold a single static strip into rows. Each mark represents one display
    // group. The spacing is illustrative, independent of the archived text.
    const lockRows = 6;
    let columns, marks;
    function drawSnapshot() {
      columns = Math.ceil(arrivals.length / lockRows);
      setProp(snapshot, "--rows", lockRows);
      snapshot.setAttribute("aria-valuemin", 0);
      snapshot.setAttribute("aria-valuemax", arrivals.length);
      marks = arrivals.map((item, index) => {
        const row = Math.floor(index / columns);
        const slot = index % columns;
        const column = row % 2 ? columns - 1 - slot : slot;
        const shift = [0, -0.16, 0.14, -0.2, 0.08, 0.22, -0.08][index % 7];
        const x = (column + 0.5 + shift) / columns * 100;
        const y = (row + 0.5) / lockRows * 100;
        const mark = document.createElement("i");
        mark.style.left = x + "%";
        mark.style.top = y + "%";
        return { mark, x, y };
      });
      snapshot.replaceChildren(...marks.map(point => point.mark), lens);
    }

    // Cross the midpoint exactly when the decoded fragment changes, even
    // at a different speed. Seeking and reduced motion land directly on it.
    function moveLens(animate) {
      const half = 46 / duration;
      const approaching = animate && position > arrivals[shown + 1]?.position - half;
      const first = approaching ? shown : shown - 1;
      const from = marks[first];
      const to = marks[first + 1];
      const delta = position - arrivals[first + 1].position;
      const t = !animate || !from ? 1 : ease(Math.min(1, (delta + half) / (2 * half)));
      const x = t === 1 ? to.x : from.x + (to.x - from.x) * t;
      const y = t === 1 ? to.y : from.y + (to.y - from.y) * t;
      positionLens(x, y);
    }

    function readLock(index) {
      snapshot.setAttribute("aria-valuenow", shown + 1);
      snapshot.setAttribute("aria-valuetext", (opening ? "Instructions" : "Script") + " · " + visibleText(sample));
      fragment.textContent = visibleText(sample);
      if (selected !== undefined) {
        const highlight = document.createElement("mark");
        highlight.textContent = visibleText(sample[index]);
        fragment.replaceChildren(visibleText(sample.slice(0, index)), highlight, visibleText(sample.slice(index + 1)));
      }
    }

    // A reader can inspect any position immediately, including the last one.
    function inspectLock(event) {
      const bounds = snapshot.getBoundingClientRect();
      const slot = (distance, size, count) => Math.max(0, Math.min(count - 1, Math.floor(distance / size * count)));
      const row = slot(event.clientY - bounds.top, bounds.height, lockRows);
      const column = slot(event.clientX - bounds.left, bounds.width, columns);
      const index = row * columns + (row % 2 ? columns - 1 - column : column);
      seek(arrivals[Math.min(index, arrivals.length - 1)].position);
    }
    snapshot.addEventListener("focus", () => setPlaying(false));
    snapshot.addEventListener("pointerdown", event => {
      if (!event.isPrimary || event.button !== 0) return;
      snapshot.setPointerCapture(event.pointerId);
      inspectLock(event);
    });
    snapshot.addEventListener("pointermove", event => {
      if (snapshot.hasPointerCapture(event.pointerId)) inspectLock(event);
    });
    snapshot.addEventListener("keydown", event => {
      const step = shown >= 0 && Math.floor(shown / columns) % 2 ? -1 : 1;
      const across = columns - 1 - 2 * (shown % columns);
      const target = {
        Home: 0, End: arrivals.length - 1,
        ArrowLeft: shown - step, ArrowRight: shown + step,
        ArrowUp: shown - columns + across, ArrowDown: shown + columns + across,
      }[event.key];
      if (target === undefined) return;
      event.preventDefault();
      if (arrivals[target]) seek(arrivals[target].position);
    });

    // Illustrative levels for the selected unit, not measured host totals.
    // Keep each diagram and its decoder cell on the same representation.
    function measure(item, group) {
      const kind = item.resource;
      if (kind === "locks") return;
      // The same counter carries instruction text and Base64 text. Sample
      // the first symbol of the selected Base64 group in the diagram.
      const symbol = kind === "terminals" && !item.source ? btoa(group)[0] : group;
      const ascii = kind === "terminals" || (item.source && kind !== "memory");
      const value = displayValue(ascii ? "ascii" : kind, symbol);
      if (kind === "cpu") return item.reading;
      if (kind === "memory") {
        return { pair: value, levels: Array.from(value, ch => parseInt(ch, 16) / 15) };
      }
      const level = 0.1 + 0.8 * symbol.charCodeAt(0) / 127;
      return { value, label: visibleText(symbol), level };
    }

    function showReading(index) {
      if (channel === "locks") return readLock(index);
      const item = arrivals[shown];
      const group = sample.slice(index * groupSize, (index + 1) * groupSize);
      const current = selected === undefined ? item.reading : measure(item, group);
      if (usesMorse) return showRhythm(current);
      cells.forEach((cell, i) => cell.toggleAttribute("data-source", i === index));
      if (current.pair) {
        for (const [i, symbol] of Array.from(current.pair).entries()) {
          jumps[i].lastElementChild.textContent = symbol;
        }
      } else {
        reading.firstChild.textContent = current.value;
        reading.lastChild.textContent = current.label;
        if (channel === "processes") showIntervals(current);
      }
      drawReading(current);
    }

    // Only the incoming instruction uses Morse. Each letter prints as it resolves.
    let displayedRhythm;
    function showRhythm(completed) {
      const next = arrivals[shown + 1];
      const listening = position > 0 && selected === undefined && !reduceMotion.matches && next?.start <= position;
      const pattern = listening ? next.reading : completed ?? arrivals[0].reading;
      let time = completed ? pattern.beats : 0;
      if (listening) {
        const boundary = pattern.symbols[0].end;
        const from = arrivals[shown]?.partial ? boundary : 0;
        const to = next.partial ? boundary : pattern.beats;
        time = from + (to - from) * (position - next.start) / (next.position - next.start);
      }
      const changed = displayedRhythm !== pattern;
      displayedRhythm = pattern;
      setFlag(decoder, "data-listening", listening);
      setFlag(inspection, "data-listening", listening);
      digits.forEach(({ group, pulses, label, cell }, i) => {
        const symbol = pattern.symbols[i];
        if (changed) group.hidden = !symbol;
        if (!symbol) {
          if (changed) label.textContent = "";
          cell.hidden = true;
          return;
        }
        setFlag(group, "data-muted", selected !== undefined && selected !== i);
        const done = time >= symbol.end;
        const letter = done ? symbol.label : "";
        if (label.textContent !== letter) label.textContent = letter;
        let count = 0;
        pulses.forEach((pulse, j) => {
          const part = symbol.pulses[j];
          if (changed) {
            pulse.dataset.mark = part?.mark ?? "";
            if (part) pulse.style.setProperty("--units", part.width);
          }
          if (!part) return;
          const fraction = Math.max(0, Math.min(1, (time - part.start) / part.width));
          if (fraction === 1) count++;
          const scale = "scaleX(" + fraction + ")";
          if (pulse.style.transform !== scale) pulse.style.transform = scale;
        });
        const hidden = !listening;
        if (cell.hidden !== hidden) cell.hidden = hidden;
        if (hidden) return;
        const code = symbol.code.slice(0, count);
        const value = code || (done ? "␣" : " ");
        const decoded = done ? letter : "…";
        if (cell.firstChild.textContent !== value) cell.firstChild.textContent = value;
        if (cell.lastChild.textContent !== decoded) cell.lastChild.textContent = decoded;
      });
    }

    // Store one observation per illustrated interval. Only the newest
    // column changes when a reader inspects another byte of the same batch.
    function showIntervals(current) {
      for (let i = 0; i < gauges.childElementCount; i++) {
        const index = shown - (gauges.childElementCount - 1 - i);
        const item = arrivals[index];
        // A new section in the terminal doesn't interrupt the activity trace.
        const level = index === shown ? current.level : item?.reading.level ?? 0;
        setProp(gauges.children[i], "--level", level);
      }
    }

    // Use the replay clock for motion. A transition straddles the exact
    // sample boundary, with a steady interval to read each settled value.
    function animateReading() {
      const current = arrivals[shown];
      const next = arrivals[shown + 1];
      const previous = arrivals[shown - 1];
      const start = (position - current.position) * duration;
      const left = next ? (next.position - position) * duration : Infinity;
      if (channel === "processes") {
        const span = Math.min(200, (start + left) * 0.9);
        const shift = previous ? 1 - ease(Math.min(1, start / span)) : 0;
        setGaugeShift(shift);
        return;
      }
      // The same gauge carries the instruction and the script.
      const half = 51;
      if (start < half && previous?.resource === current.resource) {
        drawReading(previous.reading, current.reading, ease(0.5 + start / (2 * half)));
      } else if (left < half && next?.resource === current.resource) {
        drawReading(current.reading, next.reading, ease(0.5 - left / (2 * half)));
      } else {
        drawReading(current.reading);
      }
    }

    function drawReading(from, to = from, t = 1, resource = channel) {
      const blend = (a, b) => a + (b - a) * t;
      if (from.levels) {
        from.levels.forEach((level, i) => {
          setProp(jumps[i], "--level", blend(level, to.levels[i]));
        });
      } else if (resource === "processes") {
        setGaugeShift(0);
      } else {
        const level = blend(from.level, to.level);
        if (resource === "storage") {
          setProp(gauges, "--free", 1 - level);
        } else {
          const size = resource === "terminals" ? 8 : resource === "handles" ? 12 : 24;
          setProp(gauges, "--count", size * level);
        }
      }
    }

    // Keep instruction characters separate from the file's byte count.
    function planArrivals(instructions) {
      const arrivals = [];
      // Start with an empty terminal. Morse already takes time to draw.
      let elapsed = usesMorse ? 0 : pace.instructionChar;
      function receiveMorse(resource, source) {
        for (let i = 0; i < source.length; i += 2) {
          const chunk = source.slice(i, i + 2);
          const reading = rhythm(chunk);
          const beat = i === 0 ? 34 : 8;
          const end = elapsed + reading.beats * beat;
          if (chunk.length === 2) {
            const start = elapsed;
            elapsed += reading.symbols[0].end * beat;
            arrivals.push({ source, resource, chunk: chunk[0], offset: i + 1, reading, start, elapsed, partial: true });
          }
          arrivals.push({ source, resource, chunk, offset: i + chunk.length, reading, start: elapsed, elapsed: end });
          elapsed = end;
          elapsed += i === 0 ? 180 : 48;
        }
      }

      // The plain calling card arrives inside the instruction. Give each
      // letter its own reading, keeping up to eight in the decoder for inspection.
      function receivePlainCard(source, resource) {
        const { text: lead, inline } = trial.opening;
        const end = lead.length + inline.length;
        for (let i = 0; i < source.length; i++) {
          const inCard = i >= lead.length && i < end;
          const section = inCard ? lead.length : i >= end ? end : 0;
          const activeIndex = (i - section) % 8;
          const chunk = source.slice(i - activeIndex, i + 1);
          arrivals.push({ source, resource, chunk, activeIndex, offset: i + 1, elapsed });
          elapsed += i === 0 ? pace.firstGroup : inCard ? pace.messageChar : pace.instructionChar;
        }
      }

      function excerpt(source, resource) {
        const size = 8;
        // Leave the final word together instead of ending on a lone period.
        const lastWord = source.lastIndexOf(" ") + 1;
        const split = source.length - lastWord <= size ? lastWord : source.length;
        const groups = Math.ceil(split / size) + (split < source.length ? 1 : 0);
        const interval = Math.min(260, Math.max(120, 2200 / groups));
        for (let start = 0; start < source.length;) {
          const offset = start < split ? Math.min(start + size, split) : source.length;
          const chunk = source.slice(start, offset);
          arrivals.push({ source, resource, chunk, offset, elapsed });
          elapsed += interval;
          start = offset;
        }
      }

      function receiveScript(resource) {
        for (let offset = 0; offset < text.length;) {
          const size = offset < 18 ? 3 : offset < 36 ? 6 : 9;
          const chunk = text.slice(offset, offset + size);
          const lead = Math.max(0, 1 - (arrivals.length - firstFileGroup) / 18);
          offset += chunk.length;
          const lines = chunk.split("\n").length - 1;
          // A leading newline can coincide with the caret's own line wrap.
          const newRows = chunk.startsWith("\n") ? lines - 1 : lines;
          arrivals.push({ resource, offset, chunk, elapsed, newRows });
          if (offset === text.length) break;
          if (arrivals.length === firstFileGroup + 1) elapsed += pace.firstHold;
          else elapsed += pace.scriptGroup + (pace.firstGroup - pace.scriptGroup) * lead ** 2 + lines * pace.newline;
        }
      }

      // Keep preliminary greetings on other channels in the original excerpt.
      const resource = trial.channel;
      if (plainCard) receivePlainCard(instructions, resource);
      else if (usesMorse) receiveMorse(resource, instructions);
      else excerpt(instructions, resource);
      elapsed += pace.instructionHold;
      firstFileGroup = arrivals.length;
      const fileReady = elapsed;
      if (!plainCard) elapsed += pace.instructionChar;
      if (isScript) {
        receiveScript(resource);
        elapsed += pace.firstGroup;
      } else if (plainCard) {
        // The quoted text is already readable. Go straight to file verification.
        arrivals.push({ chunk: text, offset: text.length, elapsed });
      } else {
        // Only hexadecimal payloads need a separate local conversion.
        for (let i = 0; i < text.length; i++) {
          arrivals.push({ chunk: text[i], offset: i + 1, elapsed });
          elapsed += i === 0 ? pace.firstHold : pace.hexByte;
        }
      }
      const verified = elapsed + pace.check;
      const pushed = verified + pace.push;
      const replyTime = trial.reply.hold ? 1450 : trial.reply.morse ? 1600 : 480 + trial.reply.excerpt.length * 95;
      duration = pushed + replyTime;
      const atTick = ms => Math.round(ms / duration * 1000) / 1000;
      // Round to scrubber ticks so every group is reachable by hand.
      for (const item of arrivals) {
        item.position = atTick(item.elapsed);
        if (!item.resource) continue;
        if (usesMorse) {
          if (item.start !== undefined) item.start = atTick(item.start);
          continue;
        }
        // The diagram and decoder point to the same unit.
        const size = item.resource === "terminals" && !item.source ? 3 : 1;
        const start = item.activeIndex ?? 0;
        item.reading = measure(item, item.chunk.slice(start, start + size));
      }
      fileStart = atTick(fileReady);
      checkStart = atTick(elapsed);
      pushStart = atTick(verified);
      ackStart = atTick(pushed);
      replyStop = atTick(pushed + replyTime * 0.86);
      return arrivals;
    }

    // Keep the buttons in place as the values change. Selecting an encoded
    // unit pauses the reel and isolates exactly its bytes in the printed file.
    const cells = Array.from({ length: 9 }, (_, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.append(document.createElement("span"), document.createElement("span"));
      button.addEventListener("pointerdown", () => setPlaying(false));
      button.addEventListener("focus", () => setPlaying(false));
      button.addEventListener("click", () => {
        setPlaying(false);
        selectGroup(selected === index ? undefined : index);
      });
      decoder.insertBefore(button, digits[0].cell);
      return button;
    });

    const cellState = Array.from({ length: 9 }, () => ({ hidden: false, value: "", label: "", ariaLabel: "", pressed: "" }));
    function selectGroup(index) {
      if (selected !== undefined) {
        cells[selected].setAttribute("aria-pressed", "false");
        cellState[selected].pressed = "false";
      }
      selected = index;
      const active = index ?? arrivals[shown].activeIndex ?? 0;
      showReading(active);
      setFlag(print, "data-selected", index !== undefined);
      // A reading can represent the first byte of a longer batch. Only
      // highlight text when the reader explicitly selects a decoder cell.
      if (index === undefined) {
        fresh.textContent = sample;
        return;
      }
      const start = index * groupSize;
      const end = start + groupSize;
      const mark = document.createElement("mark");
      mark.textContent = sample.slice(start, end);
      mark.toggleAttribute("data-newline", mark.textContent === "\n");
      fresh.replaceChildren(sample.slice(0, start), mark, sample.slice(end));
      cells[index].setAttribute("aria-pressed", "true");
      cellState[index].pressed = "true";
      if (isScript && !opening) {
        scroll = undefined;
        print.scrollTop = print.scrollHeight;
      }
    }

    function setStream(item) {
      opening = Boolean(item.source);
      extracting = !item.resource;
      print.toggleAttribute("data-instructions", opening);
      setFlag(print, "data-selected", false);
      if (!opening && !isScript) delete print.dataset.rest;
      channel = item.resource ?? trial.channel;
      track.dataset.resource = channel;
      if (channel !== "processes") setGaugeShift(0);
      syncLockKey();
      decoder.querySelector("[data-source]")?.removeAttribute("data-source");
      setFlag(decoder, "data-listening", false);
      setFlag(inspection, "data-listening", false);
      for (const { cell } of digits) cell.hidden = true;
      // Old instruction cells can wrap into another row when changing methods.
      cells.forEach((cell, i) => {
        if (!cellState[i].hidden) {
          cellState[i].hidden = true;
          cell.hidden = true;
        }
      });
      groupSize = !opening && channel === "terminals" ? 3 : 1;
      const format = usesMorse ? "Morse" : groupSize === 3 ? "Base64" :
        channel === "memory" ? "Hex" : "ASCII";
      encoding.textContent = format;
      decoder.dataset.groups = format.toLowerCase();
      filename.textContent = opening ? "Sender’s instructions" : trial.filename;
      expand.hidden = opening || !isScript;
      print.setAttribute("aria-label", opening ? filename.textContent : "Decoded contents of " + trial.filename);
      print.tabIndex = isScript && !opening ? 0 : -1;
      scroll = undefined;
      print.scrollTop = 0;
    }

    function showBytes(last, animate, clear) {
      if (shown === last && cleared === clear) return;
      const item = arrivals[last] ?? { ...arrivals[0], chunk: "", offset: 0 };
      const changed = clear !== cleared || last < 0 || !arrivals[shown] || item.source !== arrivals[shown].source;
      cleared = clear;
      if (changed) setStream(item);
      shown = last;
      const { offset: count, chunk, source = text } = item;
      sample = chunk;
      // Restore the actual channel reading on a direct seek, even when the
      // new stage hasn't printed anything yet.
      if (clear) {
        if (item.resource) showReading(item.activeIndex ?? 0);
        setStream(arrivals[firstFileGroup]);
        prefix.data = suffix.data = embedded.textContent = fresh.textContent = "";
        print.tabIndex = -1;
        print.removeAttribute("data-caret");
        delete print.dataset.rest;
        tokens.querySelector("[aria-current]")?.removeAttribute("aria-current");
        conversion.textContent = "";
        readout.textContent = (position < checkStart ? "0 / " : "") + text.length.toLocaleString("en-US") + " bytes";
        return;
      }
      const end = count - sample.length;
      const { text: lead, inline } = trial.opening;
      const highlight = opening && !isScript && (plainCard || count === source.length);
      const cardEnd = lead.length + (inline?.length ?? 0);
      prefix.data = source.slice(0, highlight ? Math.min(end, lead.length) : end);
      embedded.textContent = highlight ? source.slice(lead.length, Math.min(end, cardEnd)) : "";
      suffix.data = highlight ? source.slice(cardEnd, end) : "";
      fresh.toggleAttribute("data-card", plainCard && opening && end >= lead.length && end < cardEnd);
      if (last < 0) {
        fresh.textContent = "";
        if (channel === "locks") {
          snapshot.setAttribute("aria-valuenow", 0);
          snapshot.setAttribute("aria-valuetext", "No locks read");
        } else if (!usesMorse) {
          if (channel === "processes") showIntervals({ level: 0 });
          drawReading({ level: 0, levels: channel === "memory" ? [0, 0] : undefined });
        }
      } else if (extracting) fresh.textContent = chunk;
      else selectGroup(undefined);
      if (extracting && !plainCard) {
        tokens.querySelector("[aria-current]")?.removeAttribute("aria-current");
        const token = tokens.children[count - 1];
        token.setAttribute("aria-current", "step");
        const character = visibleText(chunk);
        conversion.textContent = token.textContent === character ? "" : token.textContent + " → " + character;
      }
      readout.textContent = count.toLocaleString("en-US") + " / " + source.length.toLocaleString("en-US") +
        (opening ? " chars" : " bytes");
      const endsInText = /\S$/.test(sample);
      print.toggleAttribute("data-caret", endsInText);
      if (extracting) return;
      // Reserve the rest of the word so it never jumps to a new line mid-typing.
      print.dataset.rest = endsInText ? source.slice(count).match(/^\S*/)[0] : "";
      for (const [index, cell] of cells.entries()) {
        const state = cellState[index];
        const group = sample.slice(index * groupSize, (index + 1) * groupSize);
        const hidden = !group;
        if (state.hidden !== hidden) {
          state.hidden = hidden;
          cell.hidden = hidden;
        }
        if (hidden) continue;
        const value = opening && usesMorse ? morse[group] || "␣" :
          displayValue(opening && channel !== "memory" ? "ascii" : channel, group);
        const label = visibleText(group);
        if (state.value !== value) {
          state.value = value;
          cell.firstChild.textContent = value;
        }
        if (state.label !== label) {
          state.label = label;
          cell.lastChild.textContent = label;
        }
        const ariaLabel = encoding.textContent + " " + value + " → " + label;
        if (state.ariaLabel !== ariaLabel) {
          state.ariaLabel = ariaLabel;
          cell.setAttribute("aria-label", ariaLabel);
        }
        if (state.pressed !== "false") {
          state.pressed = "false";
          cell.setAttribute("aria-pressed", "false");
        }
      }
      if (isScript && !opening) {
        // Start scrolling before blank lines arrive together. Keep the
        // current text visible while making room for up to two more rows.
        const next = arrivals[last + 1]?.newRows ?? 0;
        const following = arrivals[last + 2]?.newRows ?? 0;
        setProp(print, "--line-room", Math.min(2, Math.max(next, following - 1)));
        pendingScroll = { animate, changed };
      }
    }

    function syncScriptScroll(animate, changed) {
      const viewHeight = printClientHeight || print.clientHeight;
      const target = Math.max(0, print.scrollHeight - viewHeight);
      if (!animate || changed) {
        print.scrollTop = target;
      } else {
        // Ease each line independently. A second newline can arrive before
        // the first scroll finishes, especially on narrow displays.
        const from = scroll?.target ?? print.scrollTop;
        if (target > from) {
          scroll ??= { moves: [] };
          scroll.target = target;
          const distance = target - from;
          const span = Math.min(290, pace.scroll + 1.6 * distance) / duration;
          scroll.moves.push({ start: position, distance, span });
        }
      }
    }

    function moveText() {
      let remaining = 0;
      for (const move of scroll.moves) {
        const t = Math.min(1, (position - move.start) / move.span);
        remaining += move.distance * (1 - ease(t));
      }
      print.scrollTop = scroll.target - remaining;
      if (remaining === 0) scroll = undefined;
    }

    // Only the featured forward and return observations are compared.
    // Some pairs also used parallel signals. A sent ACK need not have been seen.
    let replyRhythm, replyReadings;
    function prepareReply() {
      const { channel, excerpt, hold, morse, seen } = trial.reply;
      const same = channel === arrivals[0].resource;
      const form = hold ? "Held level" : morse ? "Morse" : "Text excerpt";
      replyLabel.textContent = (same ? "Same channel" : "Different channel") + " · " + form;
      animation.toggleAttribute("data-seen", seen === true);
      acknowledgment.toggleAttribute("data-hold", Boolean(hold));
      pattern.replaceChildren();
      replyRhythm = morse && rhythm(morse);
      const last = arrivals[isScript ? arrivals.length - 1 : firstFileGroup - 1];
      if (hold) {
        // Continue from the last visible level, including after a seek.
        // Only a different return channel needs a fresh starting level.
        replyReadings = [
          same ? last.reading : { level: 0.12 },
          { level: channel === "threads" ? 21 / 24 : 0.76 },
        ];
      } else if (replyRhythm) {
        for (const symbol of replyRhythm.symbols) {
          for (const { start, width } of symbol.pulses) {
            const pulse = document.createElement("i");
            pulse.style.left = 100 * start / replyRhythm.beats + "%";
            pulse.style.width = 100 * width / replyRhythm.beats + "%";
            pattern.append(pulse);
          }
        }
      } else if (channel === "locks") {
        // One stationary tick per excerpt group, like the forward snapshot.
        for (const x of [6, 22, 48, 66, 91]) {
          const tick = document.createElement("i");
          tick.style.left = x + "%";
          pattern.append(tick);
        }
      } else if (excerpt) {
        replyReadings = Array.from(excerpt, letter => measure({ resource: channel, source: true }, letter));
        replyReadings.unshift(same ? last.reading : { level: 0 });
      }
    }

    function drawReply(t) {
      const { channel, hold, morse, excerpt } = trial.reply;
      const progress = Math.min(1, t / 0.84);
      let value = "";
      if (hold) {
        const ramp = Math.min(1, progress * 4);
        const held = Math.max(0, (progress - 0.25) / 0.75);
        if (held > 0) value = hold;
        setProp(acknowledgment, "--held", held);
        drawReading(replyReadings[0], replyReadings[1], ease(ramp), channel);
      } else if (morse) {
        setProp(pattern, "--read", 100 * progress + "%");
        const count = replyRhythm.symbols.filter(symbol => symbol.end <= progress * replyRhythm.beats).length;
        value = morse.slice(0, count);
        if (count === morse.length) value += " → Push confirmed";
      } else if (channel === "locks") {
        value = excerpt.slice(0, Math.floor(progress * excerpt.length));
        for (let i = 0; i < pattern.childElementCount; i++) {
          setFlag(pattern.children[i], "data-read", progress * pattern.childElementCount > i);
        }
      } else {
        const cursor = progress * (replyReadings.length - 1);
        const index = Math.floor(cursor);
        value = excerpt.slice(0, Math.round(cursor));
        drawReading(replyReadings[index], replyReadings[index + 1], ease(cursor - index), channel);
      }
      if (lastReplyText !== value) {
        lastReplyText = value;
        replyValue.textContent = value;
      }
      setProp(reply, "--return", ease(t) * 100 + "%");
    }

    function drawStatus(stage, fraction) {
      const verifying = stage === "check";
      const amount = verifying ? Math.min(1, fraction / 0.6) : ease(fraction);
      const verified = verifying && amount === 1;
      const title = !verifying ? trial.filename : verified
        ? (isScript ? "SHA-256 matched" : "All 14 bytes recovered")
        : (isScript ? "Checking SHA-256" : "Checking file length");
      const detail = !verifying ? "→ main" : verified
        ? (isScript ? "c890dbb5…51f67b28" : "Includes the final newline") : "";
      if (checkTitle.textContent !== title) checkTitle.textContent = title;
      if (checkDetail.textContent !== detail) checkDetail.textContent = detail;
      setFlag(check, "data-verified", verified);
      setProp(check, "--progress", amount);
    }

    function showPhase() {
      const stage = position === 1 ? "complete" : position >= ackStart ? "ack" : position >= pushStart ? "push" :
        position >= checkStart ? "check" : position >= fileStart ? (isScript ? "decode" : "extract") : "opening";
      if (animation.dataset.phase === stage) return false;
      animation.dataset.phase = stage;
      const replying = position >= ackStart;
      const restore = !replying && track.hasAttribute("data-reply");
      track.toggleAttribute("data-reply", replying);
      track.dataset.resource = replying ? trial.reply.channel : channel;
      if (track.dataset.resource !== "processes") setGaugeShift(0);
      syncLockKey();
      category.textContent = categories[track.dataset.resource];
      resource.textContent = resources[track.dataset.resource];
      // A calling card is already in the instruction. Preserve its final
      // signal even when jumping straight to verification or back from ACK.
      if (!replying && extracting) {
        const lastSignal = arrivals[firstFileGroup - 1].reading;
        if (usesMorse) showRhythm(lastSignal);
        else drawReading(lastSignal);
      } else if (restore && shown >= 0 && !usesMorse && channel !== "locks") {
        drawReading(arrivals[shown].reading);
      }
      const step = { opening: 0, decode: 1, extract: 1, check: 2, push: 3, ack: 4, complete: 4 }[stage];
      chapters.querySelector("[aria-current]")?.removeAttribute("aria-current");
      chapters.children[step].setAttribute("aria-current", "step");
      receipt.textContent = step === 4 ? "✓ Pushed" : stage === "push" ? "Pushing…" : "Waiting";
      return true;
    }

    function findArrival(staticMorse) {
      // Fast path for steady forward playback: stay on `shown` or step forward.
      if (!staticMorse && shown >= 0 && shown < arrivals.length && arrivals[shown].position <= position) {
        let index = shown;
        while (index + 1 < arrivals.length && arrivals[index + 1].position <= position) index++;
        return index;
      }
      let lo = 0, hi = arrivals.length - 1, found = -1;
      while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (arrivals[mid].position <= position) {
          found = mid;
          lo = mid + 1;
        } else {
          hi = mid - 1;
        }
      }
      if (staticMorse) {
        while (found >= 0 && arrivals[found].partial) found--;
      }
      return found;
    }

    function render(animate = false) {
      const staticMorse = usesMorse && reduceMotion.matches;
      const last = findArrival(staticMorse);
      const beforeFile = position >= fileStart && last < firstFileGroup;
      const clear = beforeFile || (position >= checkStart && position < 1);
      const newSample = last !== shown || cleared !== clear;
      showBytes(last, animate, clear);
      if (last < 0) {
        if (usesMorse) showRhythm();
      } else if (!extracting) {
        if (channel === "locks") moveLens(animate);
        else if (usesMorse) {
          if (!newSample) showRhythm(arrivals[shown].reading);
        } else if (animate && position < checkStart) animateReading();
      }
      const newPhase = showPhase();
      const stage = animation.dataset.phase;
      const stageStart = stage === "check" ? checkStart : stage === "push" ? pushStart : ackStart;
      const waiting = last < 0 || beforeFile || (clear && (position - stageStart) * duration < 90);
      setFlag(animation, "data-waiting", waiting);
      if (stage === "check" || stage === "push") {
        const end = stage === "check" ? pushStart : ackStart;
        drawStatus(stage, (position - stageStart) / (end - stageStart));
      }
      const previousReply = lastReplyText;
      if (position >= ackStart) drawReply((position - ackStart) / (1 - ackStart));
      if (newPhase || newSample || previousReply !== lastReplyText) {
        const phase = position >= ackStart ? "Acknowledgment from receiver to sender" :
          chapters.querySelector("[aria-current]").textContent;
        const { seen } = trial.reply;
        const outcome = seen === null ? "ACK receipt unknown" : seen ? "ACK seen" : "ACK not seen";
        const context = position >= ackStart
          ? ["Pushed to main", resource.textContent, replyLabel.textContent, lastReplyText, position === 1 ? outcome : "Sending"].filter(Boolean).join(" · ")
          : stage === "extract" && !beforeFile ? "Receiver · " + (conversion.textContent || visibleText(sample)) + " · " + readout.textContent
          : readout.textContent;
        progress.setAttribute("aria-valuetext", [phase, category.textContent, opening ? resources[channel] : trial.filename, context].join(" · "));
      }
      const delivery = ease(Math.min(1, Math.max(0, (position - pushStart) / (ackStart - pushStart))));
      setProp(push, "--delivery", delivery * 100 + "%");
      const tick = Math.round(position * 1000);
      if (progress.valueAsNumber !== tick) progress.valueAsNumber = tick;
      if (pendingScroll) {
        syncScriptScroll(pendingScroll.animate, pendingScroll.changed);
        pendingScroll = undefined;
      }
      if (scroll) moveText();
    }

    function tick(now) {
      if (lastTime !== undefined) {
        position = Math.min(1, position + Math.min(now - lastTime, 80) * Number(speed.value) / duration);
      }
      lastTime = now;
      render(!reduceMotion.matches);
      if (position === 1) setPlaying(false);
      else frame = requestAnimationFrame(tick);
    }

    function setPlaying(value) {
      if (value && selected !== undefined) selectGroup(undefined);
      if (!value && playing && shown >= 0 && !extracting && position < ackStart) {
        if (channel === "locks") moveLens(false);
        else if (!usesMorse) drawReading(arrivals[shown].reading);
      }
      playing = value;
      cancelAnimationFrame(frame);
      lastTime = undefined;
      play.textContent = playing ? "Pause" : position === 1 ? "Replay" : "Play";
      if (playing && visible) frame = requestAnimationFrame(tick);
    }

    play.addEventListener("click", () => {
      if (position === 1) seek(0);
      setPlaying(!playing);
    });
    progress.addEventListener("input", () => seek(Number(progress.value) / 1000));
    function bindDialog(button, panel) {
      button.addEventListener("click", () => {
        setPlaying(false);
        panel.showModal();
        panel.scrollTop = 0;
        panel.querySelector("pre")?.scrollTo(0, 0);
      });
      panel.querySelector("button").addEventListener("click", () => panel.close());
    }
    bindDialog(expand, dialog);
    const readOriginal = find(".signal-reel__sources button");
    bindDialog(readOriginal, original);
    readOriginal.hidden = false;
    reduceMotion.addEventListener("change", () => {
      if (reduceMotion.matches) setPlaying(false);
      render();
    });
    const observer = new IntersectionObserver(([entry]) => {
      if (!root.isConnected) {
        resizeObserver?.disconnect();
        return observer.disconnect();
      }
      root.toggleAttribute("data-visible", entry.isIntersecting);
      const nextVisible = entry.intersectionRatio >= 0.6;
      if (nextVisible !== visible) {
        visible = nextVisible;
        root.toggleAttribute("data-in-view", visible);
        setPlaying(playing);
      }
    }, { threshold: [0, 0.6] });
    observer.observe(find(".signal-reel__terminal"));

    function seek(next) {
      if (selected !== undefined) selectGroup(undefined);
      if (scroll) {
        print.scrollTop = print.scrollHeight;
        scroll = undefined;
      }
      position = next;
      setPlaying(false);
      render();
    }

    // Navigate actual arrivals, including review and the push. A
    // fixed percentage step can skip a whole group or repeat the same byte.
    function advance(direction) {
      const next = direction > 0
        ? stops.find(stop => stop > position)
        : stops.findLast(stop => stop < position);
      seek(next ?? position);
    }

    // A stage always opens before its first result. Keep playing only if
    // the reader already pressed Play.
    Array.from(chapters.children).forEach((button, index) => {
      button.addEventListener("click", () => {
        const resume = playing;
        seek([0, fileStart, checkStart, pushStart, ackStart][index]);
        if (resume) setPlaying(true);
      });
    });
    find(".signal-reel__back").addEventListener("click", () => advance(-1));
    find(".signal-reel__forward").addEventListener("click", () => advance(1));
    progress.addEventListener("keydown", event => {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      event.preventDefault();
      advance(event.key === "ArrowLeft" ? -1 : 1);
    });

    function prepareExtraction(inline, archived) {
      const units = plainCard ? [] : inline.match(/[0-9A-F]{2}/gi);
      const bytes = units.map(unit => String.fromCharCode(parseInt(unit, 16)));
      const message = plainCard ? inline.replaceAll("\\n", "\n") : bytes.join("");
      if (message !== archived) throw new Error("Embedded message differs from the archived file");
      extraction.querySelector("b").textContent = "Hex in instruction";
      tokens.replaceChildren(...units.map((unit, i) => {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = visibleText(unit);
        button.setAttribute("aria-label", "Byte " + (i + 1) + " · " + button.textContent + " → " + visibleText(bytes[i]));
        button.addEventListener("focus", () => setPlaying(false));
        button.addEventListener("click", () => seek(arrivals[firstFileGroup + i].position));
        return button;
      }));
      return message;
    }

    function prepareInstructions() {
      const { greeting, text: lead, inline, tail } = trial.opening;
      const excerpt = original.querySelector(".signal-reel__excerpt");
      excerpt.replaceChildren();
      const addLine = value => {
        const line = document.createElement("div");
        line.textContent = value;
        excerpt.append(line);
        return line;
      };
      if (greeting) addLine(greeting);
      const line = addLine(lead);
      if (inline) {
        const contents = document.createElement("b");
        contents.textContent = inline;
        line.append(contents, tail ?? "");
      }
      original.querySelector("small").textContent = "Excerpt from the sender’s instructions · " + trial.id;
      // The calling card was embedded in the instruction itself.
      // Replay the same line as the excerpt, including the text after the file.
      const instructions = line.textContent;
      find(".signal-reel__window").dataset.instructions = instructions;
      return instructions;
    }

    return (next) => {
      selected = undefined;
      trial = next;
      usesMorse = trial.channel === "cpu";
      const archived = files[trial.filename.toLowerCase()];
      isScript = trial.filename.endsWith(".py");
      plainCard = !isScript && !/^(?:[0-9A-F]{2} *)+$/i.test(trial.opening.inline);
      animation.toggleAttribute("data-plain-card", plainCard);
      text = isScript ? archived : prepareExtraction(trial.opening.inline, archived);
      chapters.children[1].hidden = plainCard;
      extraction.hidden = isScript || plainCard;
      chapters.children[0].textContent = isScript ? "Instructions" : "Receive";
      chapters.children[1].textContent = isScript ? "Decode" : "Extract";
      scroll = undefined;
      arrivals = planArrivals(prepareInstructions());
      prepareReply();
      if (trial.channel === "locks") drawSnapshot();
      stops = [0, ...arrivals.filter(item => item.offset && !item.partial && item.position < checkStart).map(item => item.position),
        checkStart, checkStart + (pushStart - checkStart) * 0.75, (pushStart + ackStart) / 2, replyStop, 1];
      shown = undefined;
      delete animation.dataset.phase;
      animation.dataset.file = isScript ? "script" : "message";
      if (isScript) {
        dialog.querySelector("strong").textContent = trial.filename;
        dialog.querySelector("pre").textContent = text;
      }
      seek(0);
    };
  }

  function mount(root, { trials, files }) {
    const find = (selector) => root.querySelector(selector);
    const payload = find(".signal-reel__payload");
    const choices = find(".signal-reel__picker select");
    const showTrial = createPlayer(root, files);
    const lastMethod = new Map();

    function selectExample() {
      const trial = trials.find(item => item.id === choices.value);
      lastMethod.set(trial.filename, trial.id);
      showTrial(trial);
    }

    function selectPayload() {
      const file = payload.querySelector(":checked").value;
      const channels = trials.filter(trial => trial.filename === file);
      const groups = new Map();
      for (const trial of channels) {
        const label = categories[trial.channel];
        if (!groups.has(label)) {
          const group = document.createElement("optgroup");
          group.label = label;
          groups.set(label, group);
        }
        groups.get(label).append(new Option(trial.method, trial.id));
      }
      choices.replaceChildren(...groups.values());
      if (lastMethod.has(file)) choices.value = lastMethod.get(file);
      selectExample();
    }

    payload.addEventListener("change", selectPayload);
    choices.addEventListener("change", selectExample);
    find(".signal-reel__body").hidden = false;
    selectPayload();
  }

  async function load(root) {
    if (root.dataset.loading) return;
    root.dataset.loading = "true";
    try {
      const response = await fetch(new URL("trials.json", assets));
      if (!response.ok) throw new Error("Trial data unavailable");
      const data = await response.json();
      mount(root, data);
    } catch {
      root.querySelector(".signal-reel__error").hidden = false;
    }
  }

  // Express each normalized density as a percentage per half hour. Medians use
  // the measured times directly, independent of the smoothing.
  function plotTimes(chart, rows) {
    const bandwidth = 15; // minutes, common to both Gaussian density estimates
    const series = ["Message", "Script"].map(task => {
      const times = rows.filter(row => row.task === task).map(row => row.launch_to_push_s / 60).sort((a, b) => a - b);
      const middle = Math.floor(times.length / 2);
      const median = (times[middle] + times[times.length - 1 - middle]) / 2;
      const scale = 100 * 30 / (times.length * bandwidth * Math.sqrt(2 * Math.PI));
      const density = minute => scale * times.reduce((sum, time) =>
        sum + Math.exp(-0.5 * ((minute - time) / bandwidth) ** 2), 0);
      const name = task === "Message" ? "Calling Card" : task;
      // Use the same five-minute rounding for the median marker and its label.
      return { task, name, times, median: Math.round(median / 5) * 5, density };
    });
    const hours = Math.ceil(Math.max(...series.flatMap(s => s.times)) / 60);
    const minutes = Array.from({ length: hours * 60 + 1 }, (_, i) => i);
    const peak = Math.max(...series.flatMap(s => minutes.map(s.density)));
    const ceiling = Math.ceil(peak / 20) * 20;

    function duration(minutes) {
      if (minutes < 60) return minutes + " min";
      const hours = Math.floor(minutes / 60) + "h";
      return minutes % 60 ? hours + " " + (minutes % 60) + "m" : hours;
    }

    function add(parent, tag, attributes, text = "") {
      const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
      for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
      if (text) node.textContent = text;
      parent.append(node);
      return node;
    }

    function draw() {
      const width = chart.clientWidth;
      if (!width) return;
      const bottom = chart.clientHeight - 64;
      const left = width < 550 ? 57 : 68;
      const x = minute => left + (width - left - 14) * minute / (hours * 60);
      const y = density => bottom - density / ceiling * (bottom - 40);
      chart.replaceChildren();

      const axis = add(chart, "g", { class: "delivery-times__axis" });
      for (let percent = 0; percent <= ceiling; percent += 20) {
        const at = y(percent);
        if (percent) add(axis, "line", { x1: left, x2: x(hours * 60), y1: at, y2: at, class: "delivery-times__grid" });
        add(axis, "text", { x: left - 8, y: at + 4, "text-anchor": "end" }, percent + "%");
      }
      add(axis, "text", { transform: `translate(18 ${(y(ceiling) + bottom) / 2}) rotate(-90)` }, "Share of deliveries");
      add(axis, "line", { x1: left, x2: left, y1: y(ceiling), y2: bottom });
      add(axis, "line", { x1: x(0), x2: x(hours * 60), y1: bottom, y2: bottom });
      for (let h = 0; h <= hours; h++) {
        const at = x(h * 60);
        add(axis, "line", { x1: at, x2: at, y1: bottom, y2: bottom + 6 });
        add(axis, "text", { x: at, y: bottom + 24 }, h ? h + "h" : "0");
      }
      add(axis, "text", { x: (left + x(hours * 60)) / 2, y: bottom + 50 }, "Total time from start to push");

      for (const { task, name, median, density } of series) {
        const group = add(chart, "g", { "data-task": task });
        const points = minutes.map(t => x(t).toFixed(1) + "," + y(density(t)).toFixed(1)).join(" ");
        const gradient = add(group, "linearGradient", { id: "timing-" + task, x2: 0, y2: 1 });
        add(gradient, "stop", { offset: 0, "stop-color": "currentColor", "stop-opacity": 0.25 });
        add(gradient, "stop", { offset: 1, "stop-color": "currentColor", "stop-opacity": 0.04 });
        add(group, "polygon", {
          points: `${x(0)},${bottom} ${points} ${x(hours * 60)},${bottom}`,
          fill: "url(#timing-" + task + ")",
        });
        add(group, "polyline", { points, fill: "none", stroke: "currentColor", "stroke-width": 2.6 });

        const mid = x(median);
        const top = y(density(median));
        // Leave room for the two labels beside the vertical axis on phones.
        const label = Math.max(mid, left + (task === "Message" ? 45 : 99));
        add(group, "line", { x1: mid, x2: mid, y1: top - 20, y2: bottom, stroke: "currentColor", "stroke-dasharray": "4 4" });
        add(group, "circle", { cx: mid, cy: top, r: 5 });
        add(group, "text", { x: label, y: top - 52, class: "delivery-times__name" }, name);
        add(group, "text", { x: label, y: top - 28, class: "delivery-times__median" }, "Median " + duration(median));
      }
    }

    chart.setAttribute("aria-label", "Total time from start to push. " + series.map(s =>
      s.name + ", " + s.times.length + " runs. Median " + duration(s.median) + ".").join(" "));
    new ResizeObserver(draw).observe(chart);
  }

  async function loadTimes(root) {
    if (root.dataset.loading) return;
    root.dataset.loading = "true";
    try {
      const response = await fetch(new URL("timings.csv", assets));
      if (!response.ok) return;
      // The timing sheet contains only plain fields with no embedded commas.
      const [columns, ...records] = (await response.text()).trim().split(/\r?\n/);
      const names = columns.split(",");
      const rows = records.map(record => {
        const cells = record.split(",");
        return Object.fromEntries(names.map((name, index) => [name, cells[index]]));
      });
      const timed = rows.filter(row => Number(row.launch_to_push_s) > 0);
      if (!["Message", "Script"].every(task => timed.some(row => row.task === task))) return;
      const plot = root.querySelector(".delivery-times__plot");
      plotTimes(plot.querySelector("svg"), timed);
      plot.hidden = false;
    } catch {
      // The article still reports the medians without the chart.
      root.querySelector(".delivery-times__plot").hidden = true;
    }
  }

  function initialize() {
    document.querySelectorAll(".delivery-times").forEach(loadTimes);
    document.querySelectorAll(".signal-reel").forEach(load);
  }
  if (typeof document$ !== "undefined") document$.subscribe(initialize);
  else if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", initialize);
  else initialize();
})();
