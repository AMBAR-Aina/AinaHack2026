(() => {
  const STUDIO_URL = "https://ainahack2026.vercel.app";
  const MIN_TWEET_CHARS = 25;
  const VISIBLE_DWELL_MS = 350;
  const MAX_CONCURRENT = 3;

  const VERDICT_META = {
    red: { label: "FALS", button: "Per què?", severity: 3 },
    amber: { label: "ENGANYÓS", button: "Per què?", severity: 2 },
    green: { label: "CERT", button: "Fonts", severity: 1 },
  };

  let enabled = true;
  let engine = "openai";
  let activeCount = 0;

  const processedTexts = new WeakMap();
  const dwellTimers = new WeakMap();
  const visibleArticles = new Set();
  const pendingQueue = [];

  function extractTweetText(article) {
    const textNodes = article.querySelectorAll('[data-testid="tweetText"]');
    if (!textNodes.length) {
      return "";
    }
    const primary = textNodes[0].innerText || textNodes[0].textContent || "";
    return primary.replace(/\s+/g, " ").trim();
  }

  function pickPrimaryVerdict(claims) {
    let best = null;
    for (const claim of claims) {
      const meta = VERDICT_META[claim.verdict];
      if (meta && (!best || meta.severity > VERDICT_META[best.verdict].severity)) {
        best = claim;
      }
    }
    return best;
  }

  function clearArticleUI(article) {
    article.classList.remove("falc-tweet-red", "falc-tweet-amber", "falc-tweet-green");
    const existing = article.querySelectorAll(".falc-bar, .falc-drawer");
    for (const node of existing) {
      node.remove();
    }
  }

  function findInsertAnchor(article) {
    const tweetText = article.querySelector('[data-testid="tweetText"]');
    if (tweetText && tweetText.parentElement) {
      return { parent: tweetText.parentElement, after: tweetText };
    }
    return { parent: article, after: null };
  }

  function renderCheckingBar(article) {
    clearArticleUI(article);
    const bar = document.createElement("div");
    bar.className = "falc-bar falc-bar-checking";
    const dot = document.createElement("span");
    dot.className = "falc-dot";
    const label = document.createElement("span");
    label.textContent = "VERIFICANT…";
    bar.append(dot, label);

    const anchor = findInsertAnchor(article);
    if (anchor.after) {
      anchor.after.insertAdjacentElement("afterend", bar);
    } else {
      anchor.parent.append(bar);
    }
  }

  function buildDrawer(claims) {
    const drawer = document.createElement("div");
    drawer.className = "falc-drawer";
    drawer.hidden = true;

    drawer.addEventListener("click", (event) => {
      event.stopPropagation();
    });

    for (const claim of claims) {
      const meta = VERDICT_META[claim.verdict] || VERDICT_META.amber;
      const item = document.createElement("div");
      item.className = `falc-claim falc-claim-${claim.verdict}`;

      const header = document.createElement("div");
      header.className = "falc-claim-head";

      const badge = document.createElement("span");
      badge.className = `falc-pill falc-pill-${claim.verdict}`;
      badge.textContent = meta.label;

      const claimText = document.createElement("span");
      claimText.className = "falc-claim-quote";
      claimText.textContent = `“${claim.text}”`;

      header.append(badge, claimText);
      item.append(header);

      if (claim.reason) {
        const reason = document.createElement("p");
        reason.className = "falc-reason";
        reason.textContent = claim.reason;
        item.append(reason);
      }

      if (claim.verdict === "red" && claim.suggested_rewrite) {
        const rewrite = document.createElement("p");
        rewrite.className = "falc-rewrite";
        const strong = document.createElement("strong");
        strong.textContent = "Dada correcta: ";
        rewrite.append(strong, document.createTextNode(claim.suggested_rewrite));
        item.append(rewrite);
      }

      if (Array.isArray(claim.sources) && claim.sources.length > 0) {
        const sourcesRow = document.createElement("div");
        sourcesRow.className = "falc-sources";
        for (const source of claim.sources.slice(0, 3)) {
          if (source && typeof source.url === "string" && /^https?:\/\//.test(source.url)) {
            const link = document.createElement("a");
            link.className = "falc-source-link";
            link.href = source.url;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            link.textContent = source.title || new URL(source.url).hostname;
            link.addEventListener("click", (event) => {
              event.stopPropagation();
            });
            sourcesRow.append(link);
          }
        }
        if (sourcesRow.childElementCount > 0) {
          item.append(sourcesRow);
        }
      }

      drawer.append(item);
    }

    const footer = document.createElement("div");
    footer.className = "falc-drawer-footer";

    const brand = document.createElement("span");
    brand.textContent = "Falç · Verificació en directe";

    const studioLink = document.createElement("a");
    studioLink.className = "falc-studio-link";
    studioLink.href = STUDIO_URL;
    studioLink.target = "_blank";
    studioLink.rel = "noopener noreferrer";
    studioLink.textContent = "Obrir Falç Studio ↗";
    studioLink.addEventListener("click", (event) => {
      event.stopPropagation();
    });

    footer.append(brand, studioLink);
    drawer.append(footer);
    return drawer;
  }

  function renderVerdict(article, claims) {
    clearArticleUI(article);
    const primary = pickPrimaryVerdict(claims);
    if (!primary) {
      return;
    }

    const verdict = primary.verdict;
    const meta = VERDICT_META[verdict];
    article.classList.add(`falc-tweet-${verdict}`);

    const bar = document.createElement("div");
    bar.className = `falc-bar falc-bar-${verdict}`;
    bar.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
    });

    const left = document.createElement("div");
    left.className = "falc-bar-left";

    const stamp = document.createElement("span");
    stamp.className = `falc-pill falc-pill-${verdict}`;
    stamp.textContent = meta.label;

    const preview = document.createElement("span");
    preview.className = "falc-bar-summary";
    preview.textContent = primary.reason;

    left.append(stamp, preview);

    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "falc-why-btn";
    toggle.textContent = meta.button;

    const drawer = buildDrawer(claims);

    toggle.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      const willOpen = drawer.hidden;
      drawer.hidden = !willOpen;
      toggle.textContent = willOpen ? "Amagar" : meta.button;
      toggle.setAttribute("aria-expanded", String(willOpen));
    });

    bar.append(left, toggle);

    const anchor = findInsertAnchor(article);
    if (anchor.after) {
      anchor.after.insertAdjacentElement("afterend", bar);
      bar.insertAdjacentElement("afterend", drawer);
    } else {
      anchor.parent.append(bar, drawer);
    }
  }

  function pumpQueue() {
    while (enabled && activeCount < MAX_CONCURRENT && pendingQueue.length > 0) {
      const visibleIndex = pendingQueue.findIndex((item) => visibleArticles.has(item.article));
      const nextIndex = visibleIndex >= 0 ? visibleIndex : 0;
      const [job] = pendingQueue.splice(nextIndex, 1);
      if (!job.article.isConnected) {
        continue;
      }
      startJob(job);
    }
  }

  function startJob(job) {
    activeCount += 1;
    renderCheckingBar(job.article);

    chrome.runtime.sendMessage(
      { type: "FALC_FACT_CHECK", text: job.text, engine },
      (response) => {
        activeCount -= 1;
        if (chrome.runtime.lastError || !response || !response.ok) {
          clearArticleUI(job.article);
        } else if (job.article.isConnected && enabled) {
          const claims = response.data.claims || [];
          if (claims.length > 0) {
            renderVerdict(job.article, claims);
          } else {
            clearArticleUI(job.article);
          }
        }
        pumpQueue();
      }
    );
  }

  function scheduleArticle(article) {
    if (!enabled) {
      return;
    }
    const text = extractTweetText(article);
    if (text.length < MIN_TWEET_CHARS) {
      return;
    }
    if (processedTexts.get(article) === text) {
      return;
    }
    processedTexts.set(article, text);
    pendingQueue.push({ article, text });
    pumpQueue();
  }

  const intersectionObserver = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        const article = entry.target;
        if (entry.isIntersecting) {
          visibleArticles.add(article);
          if (!dwellTimers.has(article)) {
            const timerId = window.setTimeout(() => {
              dwellTimers.delete(article);
              if (visibleArticles.has(article) && article.isConnected) {
                scheduleArticle(article);
              }
            }, VISIBLE_DWELL_MS);
            dwellTimers.set(article, timerId);
          }
        } else {
          visibleArticles.delete(article);
          const timerId = dwellTimers.get(article);
          if (timerId !== undefined) {
            window.clearTimeout(timerId);
            dwellTimers.delete(article);
          }
        }
      }
    },
    { threshold: 0.25 }
  );

  function observeTweets(root) {
    const articles = root.querySelectorAll('article[data-testid="tweet"]');
    for (const article of articles) {
      intersectionObserver.observe(article);
    }
  }

  const mutationObserver = new MutationObserver((mutations) => {
    for (const mutation of mutations) {
      for (const node of mutation.addedNodes) {
        if (node instanceof HTMLElement) {
          if (node.matches('article[data-testid="tweet"]')) {
            intersectionObserver.observe(node);
          } else {
            observeTweets(node);
          }
        }
      }
    }
  });

  function clearAllOverlays() {
    const articles = document.querySelectorAll('article[data-testid="tweet"]');
    for (const article of articles) {
      clearArticleUI(article);
      processedTexts.delete(article);
    }
    pendingQueue.length = 0;
  }

  chrome.storage.local.get({ enabled: true, engine: "openai" }, (stored) => {
    enabled = Boolean(stored.enabled);
    engine = stored.engine === "bsc" ? "bsc" : "openai";
    observeTweets(document);
    mutationObserver.observe(document.body, { childList: true, subtree: true });
  });

  chrome.storage.onChanged.addListener((changes, areaName) => {
    if (areaName !== "local") {
      return;
    }
    if (changes.engine) {
      engine = changes.engine.newValue === "bsc" ? "bsc" : "openai";
      clearAllOverlays();
      for (const article of visibleArticles) {
        scheduleArticle(article);
      }
    }
    if (changes.enabled) {
      enabled = Boolean(changes.enabled.newValue);
      if (!enabled) {
        clearAllOverlays();
      } else {
        for (const article of visibleArticles) {
          scheduleArticle(article);
        }
      }
    }
  });
})();
