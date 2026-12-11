(() => {
  const STUDIO_URL = "https://fals.cat/studio";
  const STORAGE_CACHE_KEY = "falsVerdictCacheV3";
  const CACHE_CLEARED_AT_KEY = "falsCacheClearedAt";
  const MIN_FILTERED_CHARS = 20;
  const MIN_FILTERED_WORDS = 4;
  const PREFETCH_ROOT_MARGIN = "180px 0px";
  const VIEWPORT_DWELL_MS = 240;
  const MAX_CONCURRENT = 3;
  const SLASH_DURATION_MS = 640;
  const SHIELD_MIN_HEIGHT_PX = 204;
  const SVG_NS = "http://www.w3.org/2000/svg";

  const SLASH_TRAIL_PATH =
    "M234.6 60.6q0 .119 .046 .23 .045 .11 .13 .194 .084 .085 .194 .13 .111 .046 .23 .046 .119 0 .23-.046 .11-.045 .194-.13 .085-.084 .13-.194 .046-.111 .046-.23 0-.119-.046-.23-.045-.11-.13-.194-.084-.085-.194-.13-.111-.046-.23-.046-.119 0-.23 .046-.11 .045-.194 .13-.085 .084-.13 .194-.046 .111-.046 .23z" +
    "M266.47 60.9q0 .145 .056 .279 .055 .135 .158 .237 .102 .103 .237 .158 .134 .056 .279 .056 .145 0 .279-.056 .134-.055 .237-.158 .103-.102 .158-.237 .056-.134 .056-.279 0-.145-.056-.279-.055-.135-.158-.237-.103-.103-.237-.158-.134-.056-.279-.056-.145 0-.279 .056-.135 .055-.237 .158-.103 .102-.158 .237-.056 .134-.056 .279z" +
    "M297.74 67.1q0 .171 .065 .329 .066 .158 .187 .279 .121 .121 .279 .187 .158 .065 .329 .065 .171 0 .329-.065 .158-.066 .279-.187 .121-.121 .187-.279 .065-.158 .065-.329 0-.171-.066-.329-.065-.158-.186-.279-.121-.121-.279-.187-.158-.065-.329-.065-.171 0-.329 .065-.158 .066-.279 .187-.121 .121-.187 .279-.065 .158-.065 .329z" +
    "M327.22 79.1q0 .195 .075 .375 .074 .18 .212 .318 .138 .138 .318 .212 .18 .075 .375 .075 .195 0 .375-.075 .18-.074 .318-.212 .138-.138 .212-.318 .075-.18 .075-.375 0-.195-.075-.375-.074-.18-.212-.318-.138-.138-.318-.212-.18-.075-.375-.075-.195 0-.375 .075-.18 .074-.318 .212-.138 .138-.212 .318-.075 .18-.075 .375z" +
    "M353.99 96.4q0 .221 .084 .425 .085 .204 .241 .36 .156 .156 .36 .24 .204 .085 .425 .085 .221 0 .425-.085 .204-.084 .36-.24 .156-.156 .24-.36 .085-.204 .085-.425 0-.221-.085-.425-.084-.204-.24-.36-.156-.156-.36-.241-.204-.084-.425-.084-.221 0-.425 .084-.204 .085-.36 .241-.156 .156-.241 .36-.084 .204-.084 .425z" +
    "M377.06 118.5q0 .247 .094 .475 .095 .227 .269 .402 .175 .174 .402 .269 .228 .094 .475 .094 .247 0 .475-.094 .227-.095 .402-.269 .174-.175 .269-.402 .094-.228 .094-.475 0-.247-.094-.475-.095-.227-.269-.402-.175-.174-.403-.269-.227-.094-.474-.094-.247 0-.475 .094-.227 .095-.402 .269-.174 .175-.269 .402-.094 .228-.094 .475z" +
    "M395.53 144.5q-.001 .273 .102 .527 .104 .253 .297 .447 .192 .194 .445 .299 .252 .105 .526 .105 .273 0 .526-.105 .253-.105 .445-.299 .193-.194 .297-.447 .104-.254 .102-.527 .002-.273-.102-.527-.104-.253-.297-.447-.192-.194-.445-.299-.253-.105-.526-.105-.274 0-.526 .105-.253 .105-.445 .299-.193 .194-.297 .447-.103 .254-.102 .527z" +
    "M408.8 173.5q0 .298 .114 .574 .114 .276 .325 .487 .211 .211 .487 .325 .276 .114 .574 .114 .298 0 .574-.114 .276-.114 .487-.325 .211-.211 .325-.487 .114-.276 .114-.574 0-.298-.114-.574-.114-.276-.325-.487-.211-.211-.487-.325-.276-.114-.574-.114-.298 0-.574 .114-.276 .114-.487 .325-.211 .211-.325 .487-.114 .276-.114 .574z" +
    "M416.48 204.6q0 .322 .123 .62 .124 .298 .351 .525 .228 .228 .526 .352 .298 .123 .62 .123 .322 0 .62-.123 .298-.124 .526-.352 .227-.227 .351-.525 .123-.298 .123-.62 0-.322-.123-.62-.124-.298-.351-.526-.228-.227-.526-.351-.298-.123-.62-.123-.322 0-.62 .123-.298 .124-.526 .351-.227 .228-.351 .526-.123 .298-.123 .62z" +
    "M418.15 236.5q0 .348 .133 .67 .133 .321 .38 .567 .246 .247 .567 .38 .322 .133 .67 .133 .348 0 .67-.133 .321-.133 .567-.38 .247-.246 .38-.567 .133-.322 .133-.67 0-.348-.133-.67-.133-.321-.38-.567-.246-.247-.567-.38-.322-.133-.67-.133-.348 0-.67 .133-.321 .133-.567 .38-.247 .246-.38 .567-.133 .322-.133 .67z" +
    "M413.72 268.2q0 .374 .143 .719 .143 .346 .408 .61 .264 .265 .609 .408 .346 .143 .72 .143 .374 0 .719-.143 .346-.143 .61-.408 .265-.264 .408-.61 .143-.345 .143-.719 0-.374-.143-.719-.143-.346-.408-.61-.264-.265-.61-.408-.345-.143-.719-.143-.374 0-.72 .143-.345 .143-.609 .408-.265 .264-.408 .61-.143 .345-.143 .719z" +
    "M403.49 298.6q0 .4 .153 .769 .153 .37 .436 .652 .282 .283 .652 .436 .369 .153 .769 .153 .4 0 .769-.153 .37-.153 .652-.436 .283-.282 .436-.652 .153-.369 .153-.769 0-.4-.153-.769-.153-.37-.436-.652-.282-.283-.652-.436-.369-.153-.769-.153-.4 0-.769 .153-.37 .153-.652 .436-.283 .282-.436 .652-.153 .369-.153 .769z" +
    "M387.76 326.5q0 .426 .163 .819 .163 .393 .464 .694 .301 .301 .694 .464 .393 .163 .819 .163 .426 0 .819-.163 .393-.163 .694-.464 .301-.301 .464-.694 .163-.393 .163-.819 0-.426-.163-.819-.163-.393-.464-.694-.301-.301-.694-.464-.393-.163-.819-.163-.426 0-.819 .163-.393 .163-.694 .464-.301 .301-.464 .694-.163 .393-.163 .819z" +
    "M367.14 351q-.002 .451 .17 .868 .171 .416 .489 .736 .318 .319 .734 .492 .416 .173 .867 .173 .451 0 .867-.173 .416-.173 .734-.492 .318-.32 .49-.736 .171-.417 .169-.868 .002-.451-.169-.868-.172-.416-.49-.736-.318-.319-.734-.492-.416-.173-.867-.173-.451 0-.867 .173-.416 .173-.734 .492-.318 .32-.489 .736-.172 .417-.17 .868z" +
    "M342.21 371.3q0 .475 .182 .915 .182 .439 .518 .775 .336 .336 .775 .518 .44 .182 .915 .182 .475 0 .915-.182 .439-.182 .775-.518 .336-.336 .518-.775 .182-.44 .182-.915 0-.475-.182-.915-.182-.439-.518-.775-.336-.336-.775-.518-.44-.182-.915-.182-.475 0-.915 .182-.439 .182-.775 .518-.336 .336-.518 .775-.182 .44-.182 .915z" +
    "M313.88 386.5q0 .501 .192 .964 .192 .463 .546 .818 .354 .354 .818 .546 .463 .192 .964 .192 .501 0 .964-.192 .463-.192 .818-.546 .354-.355 .546-.818 .192-.463 .192-.964 0-.501-.192-.964-.192-.463-.546-.818-.355-.354-.818-.546-.463-.192-.964-.192-.501 0-.964 .192-.464 .192-.818 .546-.354 .355-.546 .818-.192 .463-.192 .964z" +
    "M283.25 396.2q-.001 .528 .2 1.016 .201 .489 .574 .863 .372 .374 .86 .576 .488 .202 1.016 .202 .528 0 1.016-.202 .488-.202 .86-.576 .373-.374 .574-.863 .201-.488 .2-1.016 .001-.528-.2-1.016-.201-.489-.574-.863-.372-.373-.86-.576-.488-.202-1.016-.202-.528 0-1.016 .202-.488 .203-.86 .576-.373 .374-.574 .863-.201 .488-.2 1.016z" +
    "M251.42 399.9q0 .553 .212 1.064 .211 .511 .602 .902 .391 .391 .902 .602 .511 .212 1.064 .212 .553 0 1.064-.212 .511-.211 .902-.602 .391-.391 .602-.902 .212-.511 .212-1.064 0-.553-.212-1.064-.211-.511-.602-.902-.391-.391-.902-.602-.511-.212-1.064-.212-.553 0-1.064 .212-.511 .211-.902 .602-.391 .391-.602 .902-.212 .511-.212 1.064z" +
    "M219.3 397.7q0 .577 .221 1.11 .22 .533 .628 .941 .408 .407 .941 .628 .533 .221 1.11 .221 .577 0 1.11-.221 .533-.221 .941-.628 .407-.408 .628-.941 .221-.533 .221-1.11 0-.577-.221-1.11-.221-.533-.628-.941-.408-.408-.941-.628-.533-.221-1.11-.221-.577 0-1.11 .221-.533 .22-.941 .628-.408 .408-.628 .941-.221 .533-.221 1.11z" +
    "M188.27 389.5q0 .603 .231 1.159 .23 .557 .656 .983 .427 .427 .983 .657 .557 .231 1.16 .231 .603 0 1.16-.231 .556-.23 .983-.656 .426-.427 .656-.983 .231-.557 .231-1.16 0-.603-.231-1.16-.23-.556-.656-.983-.427-.426-.983-.656-.557-.231-1.16-.231-.603 0-1.16 .231-.556 .23-.983 .656-.426 .427-.656 .983-.231 .557-.231 1.16z" +
    "M159.24 375.7q0 .629 .241 1.209 .24 .581 .685 1.025 .444 .445 1.025 .685 .58 .241 1.209 .241 .629 0 1.209-.241 .581-.24 1.025-.685 .445-.444 .685-1.025 .241-.58 .241-1.209 0-.629-.241-1.209-.24-.581-.685-1.025-.444-.445-1.025-.686-.58-.24-1.209-.24-.629 0-1.209 .241-.581 .24-1.025 .685-.445 .444-.685 1.025-.241 .58-.241 1.209z" +
    "M133.41 356.7q0 .654 .25 1.259 .251 .605 .714 1.067 .462 .463 1.067 .714 .605 .25 1.259 .25 .654 0 1.259-.25 .605-.251 1.067-.714 .463-.462 .714-1.067 .25-.605 .25-1.259 0-.654-.25-1.259-.251-.605-.714-1.067-.462-.463-1.067-.714-.605-.25-1.259-.25-.654 0-1.259 .25-.605 .251-1.067 .714-.463 .462-.714 1.067-.25 .605-.25 1.259z" +
    "M111.48 333.3q0 .68 .26 1.309 .261 .628 .742 1.109 .481 .481 1.109 .742 .629 .26 1.309 .26 .68 0 1.309-.26 .628-.261 1.109-.742 .481-.481 .742-1.109 .26-.629 .26-1.309 0-.68-.26-1.309-.261-.628-.742-1.109-.481-.481-1.109-.742-.629-.26-1.309-.26-.68 0-1.309 .26-.628 .261-1.109 .742-.481 .481-.742 1.109-.26 .629-.26 1.309z" +
    "M94.46 306.1q0 .704 .269 1.355 .27 .65 .768 1.148 .498 .498 1.148 .768 .651 .269 1.355 .269 .704 0 1.355-.269 .65-.27 1.148-.768 .498-.498 .768-1.148 .269-.651 .269-1.355 0-.704-.269-1.355-.27-.65-.768-1.148-.498-.498-1.148-.768-.651-.269-1.355-.269-.704 0-1.355 .269-.65 .27-1.148 .768-.498 .498-.768 1.148-.269 .651-.269 1.355z" +
    "M82.73 276.3q0 .73 .279 1.404 .28 .675 .796 1.191 .516 .516 1.191 .796 .674 .279 1.404 .279 .73 0 1.404-.279 .675-.28 1.191-.796 .516-.516 .796-1.191 .279-.674 .279-1.404 .001-.731-.278-1.406-.279-.675-.795-1.192-.516-.517-1.191-.797-.675-.28-1.406-.28-.731 0-1.406 .28-.675 .28-1.191 .797-.516 .517-.795 1.192-.279 .675-.278 1.406z" +
    "M76.8 244.8q0 .756 .289 1.454 .29 .699 .824 1.233 .534 .534 1.233 .824 .698 .289 1.454 .289 .756 0 1.454-.289 .699-.29 1.233-.824 .534-.534 .824-1.233 .289-.698 .289-1.454 0-.756-.289-1.454-.29-.699-.824-1.233-.534-.534-1.233-.824-.698-.289-1.454-.289-.756 0-1.454 .289-.699 .29-1.233 .824-.534 .534-.824 1.233-.289 .698-.289 1.454z";

  const VERDICT_META = {
    red: {
      label: "FALS",
      button: "Per què és fals?",
      drawerTitle: "No t'ho creguis · Fals",
      severity: 3,
    },
    amber: {
      label: "ENGANYÓS",
      button: "Per què?",
      drawerTitle: "Compte · Enganyós",
      severity: 2,
    },
    green: {
      label: "OK · CERT",
      button: "Fonts",
      drawerTitle: "Pots creure-t'ho · Cert",
      severity: 1,
    },
  };

  const TOPIC_LABELS = {
    health: "SALUT",
    nutrition: "NUTRICIÓ",
    politics: "POLÍTICA",
    economy: "ECONOMIA",
    climate: "CIÈNCIA I CLIMA",
    society: "SOCIETAT",
    technology: "TECNOLOGIA",
    sports: "ESPORT I CULTURA",
    other: "ALTRES",
  };

  const DANGER_META = {
    critical: { label: "PERILL CRÍTIC", tone: "critical" },
    high: { label: "PERILL ALT", tone: "high" },
    moderate: { label: "RISC MODERAT", tone: "moderate" },
    low: { label: "RISC BAIX", tone: "low" },
    none: { label: "RISC NUL", tone: "none" },
  };

  let enabled = true;
  let engine = "openai";
  let activeCount = 0;
  let sessionEpoch = 0;

  const processedKeys = new WeakMap();
  const pageVerdictCache = new Map();
  const slashedTweetKeys = new Set();
  const observedArticles = new Set();
  const dwellTimers = new Map();
  const pendingQueue = [];

  function normalizeCacheKey(text, activeEngine) {
    return `${activeEngine}:${text.trim().replace(/\s+/g, " ").toLowerCase()}`;
  }

  function toSentenceCase(value) {
    let formatted = "";
    if (value.length > 0) {
      formatted = value.charAt(0) + value.slice(1).toLowerCase();
    }
    return formatted;
  }

  function normalizeResult(rawData) {
    const source = rawData && typeof rawData === "object" ? rawData : {};
    const claims = Array.isArray(source.claims) ? source.claims : [];
    const topic =
      typeof source.topic === "string" && source.topic.trim().length > 0
        ? source.topic.trim().toLowerCase()
        : "none";
    const dangerLevel =
      typeof source.danger_level === "string" && source.danger_level.trim().length > 0
        ? source.danger_level.trim().toLowerCase()
        : "none";
    const rawScore = source.danger_score;
    const dangerScore =
      typeof rawScore === "number" && Number.isFinite(rawScore)
        ? Math.round(Math.min(100, Math.max(0, rawScore)))
        : 0;
    return {
      claims,
      topic,
      danger_level: dangerLevel,
      danger_score: dangerScore,
    };
  }

  function buildMetaBadges(result) {
    const badges = [];
    const topicLabel = TOPIC_LABELS[result.topic];
    if (topicLabel) {
      const topicChip = document.createElement("span");
      topicChip.className = "fals-meta-chip fals-topic-chip";
      topicChip.textContent = topicLabel;
      badges.push(topicChip);
    }
    if (result.claims.length > 0) {
      const dangerMeta = DANGER_META[result.danger_level];
      if (dangerMeta) {
        const dangerChip = document.createElement("span");
        dangerChip.className = `fals-meta-chip fals-danger-chip fals-danger-${dangerMeta.tone}`;
        dangerChip.textContent = `${dangerMeta.label} · ${result.danger_score}/100`;
        badges.push(dangerChip);
      }
    }
    return badges;
  }

  function resolveCutHeadline(dangerLevel) {
    let headline = "No t'ho creguis · Tallat per la falç";
    if (dangerLevel === "critical") {
      headline = "Perill crític · Tallat per la falç";
    } else if (dangerLevel === "high") {
      headline = "Perill alt · Tallat per la falç";
    }
    return headline;
  }

  function extractTweetText(article) {
    const textNodes = article.querySelectorAll('[data-testid="tweetText"]');
    let extracted = "";
    if (textNodes.length > 0) {
      const primary = textNodes[0].innerText || textNodes[0].textContent || "";
      extracted = primary.replace(/\s+/g, " ").trim();
    }
    return extracted;
  }

  function isClientVerifiableCandidate(rawText) {
    const stripped = rawText
      .replace(/https?:\/\/\S+/gi, " ")
      .replace(/\bwww\.\S+/gi, " ")
      .replace(/@[A-Za-z0-9_]+/g, " ")
      .replace(/#[\p{L}\p{N}_]+/gu, " ")
      .replace(/[^\p{L}\p{N}\s]+/gu, " ")
      .replace(/\s+/g, " ")
      .trim();
    const words = stripped ? stripped.split(" ") : [];
    return stripped.length >= MIN_FILTERED_CHARS && words.length >= MIN_FILTERED_WORDS;
  }

  function isInViewport(element) {
    const rect = element.getBoundingClientRect();
    return rect.bottom > 0 && rect.top < window.innerHeight;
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

  function createSvgElement(tagName, attributes) {
    const node = document.createElementNS(SVG_NS, tagName);
    for (const [name, value] of Object.entries(attributes)) {
      node.setAttribute(name, value);
    }
    return node;
  }

  function createSickleSvg(className) {
    const svg = createSvgElement("svg", {
      viewBox: "0 0 120 204",
      class: className,
      "aria-hidden": "true",
      focusable: "false",
    });
    svg.append(
      createSvgElement("path", {
        d: "M4.8 72c-2.4-45.6 43.2-69.6 74.4-62.4 28.8 7.2 40.8 33.6 38.4 60-2.4 28.8-26.4 48-42 62.4l-13.2-4.8c12-16.8 28.8-33.6 30-57.6 1.2-24-15.6-38.4-37.2-38.4-21.6 0-40.8 14.4-50.4 40.8z",
        fill: "#ffffff",
      }),
      createSvgElement("path", {
        d: "M75.6 132c-1.8 3-2.4 5.4-2.4 9h-8.4c0-4.8-.6-9-2.4-13.8z",
        fill: "#ffffff",
      }),
      createSvgElement("rect", {
        x: "60.6",
        y: "139.8",
        width: "16.8",
        height: "6",
        fill: "#ffffff",
      }),
      createSvgElement("path", {
        d: "M61.8 145.2h14.4c1.2 18 .6 34.8 .6 46.8 0 7.8-15.6 7.8-15.6 0 0-12-.6-28.8 .6-46.8z",
        fill: "#c8742a",
      })
    );
    return svg;
  }

  function createSlashTrailSvg(className) {
    const svg = createSvgElement("svg", {
      viewBox: "0 0 344.85 342.68",
      class: className,
      "aria-hidden": "true",
      focusable: "false",
    });
    svg.append(
      createSvgElement("path", {
        transform: "translate(-76.8 -60)",
        d: SLASH_TRAIL_PATH,
        fill: "#ffffff",
        "fill-opacity": "0.52",
      })
    );
    return svg;
  }

  function createDiagonalSeamSvg() {
    const svg = createSvgElement("svg", {
      viewBox: "0 0 100 100",
      preserveAspectRatio: "none",
      class: "fals-cut-seam",
      "aria-hidden": "true",
      focusable: "false",
    });
    svg.append(
      createSvgElement("line", {
        x1: "0",
        y1: "57",
        x2: "100",
        y2: "43",
        class: "fals-cut-seam-glow",
        "vector-effect": "non-scaling-stroke",
      }),
      createSvgElement("line", {
        x1: "0",
        y1: "57",
        x2: "100",
        y2: "43",
        class: "fals-cut-seam-core",
        "vector-effect": "non-scaling-stroke",
      })
    );
    return svg;
  }

  function clearArticleUI(article) {
    article.classList.remove(
      "fals-tweet-red",
      "fals-tweet-amber",
      "fals-tweet-green",
      "fals-tweet-neutral",
      "fals-tweet-shielded",
      "fals-tweet-shaking"
    );
    const existing = article.querySelectorAll(
      ".fals-bar, .fals-drawer, .fals-cut-shield, .fals-slash-stage"
    );
    for (const node of existing) {
      node.remove();
    }
  }

  function findInsertAnchor(article) {
    const tweetText = article.querySelector('[data-testid="tweetText"]');
    let anchor = { parent: article, after: null, before: null };
    if (tweetText && tweetText.parentElement) {
      anchor = { parent: tweetText.parentElement, after: tweetText, before: null };
    } else {
      const actionGroup = article.querySelector('div[role="group"]');
      if (actionGroup && actionGroup.parentElement) {
        anchor = { parent: actionGroup.parentElement, after: null, before: actionGroup };
      }
    }
    return anchor;
  }

  function insertAtAnchor(anchor, elements) {
    if (anchor.after) {
      let cursor = anchor.after;
      for (const element of elements) {
        cursor.insertAdjacentElement("afterend", element);
        cursor = element;
      }
    } else if (anchor.before) {
      for (const element of elements) {
        anchor.before.insertAdjacentElement("beforebegin", element);
      }
    } else {
      anchor.parent.append(...elements);
    }
  }

  function renderCheckingBar(article) {
    clearArticleUI(article);
    const bar = document.createElement("div");
    bar.className = "fals-bar fals-bar-checking";
    bar.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
    });

    const dot = document.createElement("span");
    dot.className = "fals-dot";

    const sickle = createSickleSvg("fals-mini-sickle");

    const label = document.createElement("span");
    label.textContent = "VERIFICANT…";

    bar.append(dot, sickle, label);
    insertAtAnchor(findInsertAnchor(article), [bar]);
  }

  function renderNonFactualTag(article) {
    clearArticleUI(article);
    article.classList.add("fals-tweet-neutral");

    const bar = document.createElement("div");
    bar.className = "fals-bar fals-bar-neutral";
    bar.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
    });

    const left = document.createElement("div");
    left.className = "fals-bar-left";

    const pill = document.createElement("span");
    pill.className = "fals-pill fals-pill-neutral";
    pill.textContent = "NO ÉS UN FET VERIFICABLE";

    const note = document.createElement("span");
    note.className = "fals-bar-summary fals-bar-note";
    note.textContent = "Opinió, humor o conversa sense afirmacions verificables.";

    left.append(pill, note);
    bar.append(left);
    insertAtAnchor(findInsertAnchor(article), [bar]);
  }

  function buildDrawerSummary(result) {
    const topicLabel = TOPIC_LABELS[result.topic];
    const topicTitle = topicLabel ? toSentenceCase(topicLabel) : "General";
    const dangerMeta = DANGER_META[result.danger_level] || DANGER_META.none;
    const dangerLabel = toSentenceCase(dangerMeta.label);
    const score = result.danger_score;

    const summary = document.createElement("div");
    summary.className = "fals-drawer-summary";

    const row = document.createElement("div");
    row.className = "fals-drawer-summary-row";

    const topicItem = document.createElement("span");
    topicItem.className = "fals-drawer-metric";
    const topicKey = document.createElement("span");
    topicKey.className = "fals-drawer-metric-label";
    topicKey.textContent = "Àmbit: ";
    const topicValue = document.createElement("strong");
    topicValue.className = "fals-drawer-metric-value";
    topicValue.textContent = topicTitle;
    topicItem.append(topicKey, topicValue);

    const dangerItem = document.createElement("span");
    dangerItem.className = "fals-drawer-metric";
    const dangerKey = document.createElement("span");
    dangerKey.className = "fals-drawer-metric-label";
    dangerKey.textContent = "Índex de perill: ";
    const dangerValue = document.createElement("strong");
    dangerValue.className = `fals-drawer-metric-value fals-danger-text-${dangerMeta.tone}`;
    dangerValue.textContent = `${score}/100 (${dangerLabel})`;
    dangerItem.append(dangerKey, dangerValue);

    row.append(topicItem, dangerItem);

    const meter = document.createElement("div");
    meter.className = "fals-danger-meter";
    meter.setAttribute("role", "meter");
    meter.setAttribute("aria-label", "Índex de perill");
    meter.setAttribute("aria-valuemin", "0");
    meter.setAttribute("aria-valuemax", "100");
    meter.setAttribute("aria-valuenow", String(score));

    const fill = document.createElement("div");
    fill.className = `fals-danger-meter-fill fals-danger-fill-${dangerMeta.tone}`;
    fill.style.width = `${score}%`;

    meter.append(fill);
    summary.append(row, meter);
    return summary;
  }

  function buildDrawer(result, primaryVerdict) {
    const primaryMeta = VERDICT_META[primaryVerdict] || VERDICT_META.amber;
    const drawer = document.createElement("div");
    drawer.className = `fals-drawer fals-drawer-${primaryVerdict}`;
    drawer.hidden = true;

    drawer.addEventListener("click", (event) => {
      event.stopPropagation();
    });

    const titleRow = document.createElement("div");
    titleRow.className = "fals-drawer-header";

    const titleDot = document.createElement("span");
    titleDot.className = `fals-drawer-dot fals-drawer-dot-${primaryVerdict}`;

    const title = document.createElement("span");
    title.className = "fals-drawer-title";
    title.textContent = primaryMeta.drawerTitle;

    titleRow.append(titleDot, title);
    drawer.append(titleRow, buildDrawerSummary(result));

    for (const claim of result.claims) {
      const claimVerdict = VERDICT_META[claim.verdict] ? claim.verdict : "amber";
      const meta = VERDICT_META[claimVerdict];
      const item = document.createElement("div");
      item.className = `fals-claim fals-claim-${claimVerdict}`;

      const header = document.createElement("div");
      header.className = "fals-claim-head";

      const badge = document.createElement("span");
      badge.className = `fals-pill fals-pill-${claimVerdict}`;
      badge.textContent = meta.label;

      const claimText = document.createElement("span");
      claimText.className = "fals-claim-quote";
      claimText.textContent = `“${claim.text || ""}”`;

      header.append(badge, claimText);
      item.append(header);

      if (claim.reason) {
        const reason = document.createElement("p");
        reason.className = "fals-reason";
        reason.textContent = claim.reason;
        item.append(reason);
      }

      if (claimVerdict === "red" && claim.suggested_rewrite) {
        const rewrite = document.createElement("p");
        rewrite.className = "fals-rewrite";
        const strong = document.createElement("strong");
        strong.textContent = "Dada correcta: ";
        rewrite.append(strong, document.createTextNode(claim.suggested_rewrite));
        item.append(rewrite);
      }

      if (Array.isArray(claim.sources) && claim.sources.length > 0) {
        const sourcesRow = document.createElement("div");
        sourcesRow.className = "fals-sources";
        for (const source of claim.sources.slice(0, 3)) {
          if (source && typeof source.url === "string" && /^https?:\/\//.test(source.url)) {
            const link = document.createElement("a");
            link.className = "fals-source-link";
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
    footer.className = "fals-drawer-footer";

    const brand = document.createElement("span");
    brand.textContent = "Falç · Verificació en directe";

    const studioLink = document.createElement("a");
    studioLink.className = "fals-studio-link";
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

  function measureRawTweetHeightPx(article) {
    const articleTop = article.getBoundingClientRect().top;
    let maxBottom = 0;
    for (const child of article.children) {
      if (
        !child.classList.contains("fals-cut-shield") &&
        !child.classList.contains("fals-slash-stage") &&
        !child.classList.contains("fals-drawer")
      ) {
        const childBottom = child.getBoundingClientRect().bottom - articleTop;
        if (childBottom > maxBottom) {
          maxBottom = childBottom;
        }
      }
    }
    return Math.ceil(maxBottom);
  }

  function playSlashSequence(article, shield) {
    const staleStages = article.querySelectorAll(".fals-slash-stage");
    for (const node of staleStages) {
      node.remove();
    }
    article.classList.remove("fals-tweet-shaking");
    shield.classList.remove("fals-cut-shield-animating");
    void article.offsetWidth;

    const stage = document.createElement("div");
    stage.className = "fals-slash-stage";

    const flash = document.createElement("div");
    flash.className = "fals-slash-flash";

    const trail = createSlashTrailSvg("fals-slash-trail");

    const razor = document.createElement("div");
    razor.className = "fals-razor-line";

    const sickle = createSickleSvg("fals-slash-sickle");

    stage.append(flash, trail, razor, sickle);
    article.append(stage);
    article.classList.add("fals-tweet-shaking");
    shield.classList.add("fals-cut-shield-animating");

    setTimeout(() => {
      stage.remove();
      article.classList.remove("fals-tweet-shaking");
      shield.classList.remove("fals-cut-shield-animating");
    }, SLASH_DURATION_MS);
  }

  function renderRedVerdict(article, result, primary, cacheKey) {
    article.classList.add("fals-tweet-red", "fals-tweet-shielded");

    const drawer = buildDrawer(result, "red");

    const bar = document.createElement("div");
    bar.className = "fals-bar fals-bar-red";
    bar.hidden = true;
    bar.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
    });

    const barLeft = document.createElement("div");
    barLeft.className = "fals-bar-left";

    const barTags = document.createElement("div");
    barTags.className = "fals-bar-tags";

    const barPill = document.createElement("span");
    barPill.className = "fals-pill fals-pill-red";
    barPill.textContent = VERDICT_META.red.label;

    barTags.append(barPill, ...buildMetaBadges(result));

    const barSummary = document.createElement("span");
    barSummary.className = "fals-bar-summary";
    barSummary.textContent = primary.reason || "";

    barLeft.append(barTags, barSummary);

    const barActions = document.createElement("div");
    barActions.className = "fals-bar-actions";

    const barWhyButton = document.createElement("button");
    barWhyButton.type = "button";
    barWhyButton.className = "fals-why-btn";
    barWhyButton.textContent = VERDICT_META.red.button;
    barWhyButton.setAttribute("aria-expanded", "false");

    const reslashButton = document.createElement("button");
    reslashButton.type = "button";
    reslashButton.className = "fals-ghost-btn fals-reslash-btn";
    reslashButton.textContent = "Tornar a tallar";

    barActions.append(barWhyButton, reslashButton);
    bar.append(barLeft, barActions);

    const isUrgentDanger = result.danger_level === "critical" || result.danger_level === "high";
    const shield = document.createElement("div");
    shield.className = isUrgentDanger
      ? "fals-cut-shield fals-cut-shield-critical"
      : "fals-cut-shield";
    shield.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
    });

    const halfTop = document.createElement("div");
    halfTop.className = "fals-cut-half fals-cut-half-top";

    const halfBottom = document.createElement("div");
    halfBottom.className = "fals-cut-half fals-cut-half-bottom";

    const seam = createDiagonalSeamSvg();

    const card = document.createElement("div");
    card.className = "fals-cut-card";

    const cardHead = document.createElement("div");
    cardHead.className = "fals-cut-head";

    const cardSickle = createSickleSvg("fals-cut-sickle");

    const cardPill = document.createElement("span");
    cardPill.className = "fals-pill fals-pill-red fals-cut-stamp";
    cardPill.textContent = VERDICT_META.red.label;

    const cardHeadline = document.createElement("span");
    cardHeadline.className = "fals-cut-headline";
    cardHeadline.textContent = resolveCutHeadline(result.danger_level);

    cardHead.append(cardSickle, cardPill, cardHeadline);

    const cardReason = document.createElement("p");
    cardReason.className = "fals-cut-reason";
    cardReason.textContent = primary.reason || "Afirmació contradita per les fonts verificades.";

    const cardActions = document.createElement("div");
    cardActions.className = "fals-cut-actions";

    const shieldWhyButton = document.createElement("button");
    shieldWhyButton.type = "button";
    shieldWhyButton.className = "fals-why-btn";
    shieldWhyButton.textContent = VERDICT_META.red.button;
    shieldWhyButton.setAttribute("aria-expanded", "false");

    const revealButton = document.createElement("button");
    revealButton.type = "button";
    revealButton.className = "fals-ghost-btn";
    revealButton.textContent = "Veure el tuit";

    cardActions.append(shieldWhyButton, revealButton);
    const shieldBadges = buildMetaBadges(result);
    if (shieldBadges.length > 0) {
      const cardMeta = document.createElement("div");
      cardMeta.className = "fals-cut-meta";
      cardMeta.append(...shieldBadges);
      card.append(cardHead, cardMeta, cardReason, cardActions);
    } else {
      card.append(cardHead, cardReason, cardActions);
    }
    shield.append(halfTop, halfBottom, seam, card);

    function syncDrawerButtons(isOpen) {
      const label = isOpen ? "Amagar" : VERDICT_META.red.button;
      shieldWhyButton.textContent = label;
      shieldWhyButton.setAttribute("aria-expanded", String(isOpen));
      barWhyButton.textContent = label;
      barWhyButton.setAttribute("aria-expanded", String(isOpen));
    }

    shieldWhyButton.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      const willOpen = drawer.hidden;
      if (willOpen) {
        const rawHeightPx = measureRawTweetHeightPx(article);
        const shieldHeightPx = Math.max(SHIELD_MIN_HEIGHT_PX, rawHeightPx);
        const extraGapPx = Math.max(0, shieldHeightPx - rawHeightPx);
        shield.style.bottom = "auto";
        shield.style.height = `${shieldHeightPx}px`;
        drawer.style.marginTop = `${extraGapPx + 8}px`;
        article.append(drawer);
        drawer.hidden = false;
      } else {
        drawer.hidden = true;
        drawer.style.marginTop = "";
        shield.style.bottom = "";
        shield.style.height = "";
      }
      syncDrawerButtons(willOpen);
    });

    revealButton.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      shield.hidden = true;
      shield.style.bottom = "";
      shield.style.height = "";
      article.classList.remove("fals-tweet-shielded");
      bar.hidden = false;
      drawer.style.marginTop = "";
      bar.insertAdjacentElement("afterend", drawer);
      syncDrawerButtons(!drawer.hidden);
    });

    barWhyButton.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      const willOpen = drawer.hidden;
      drawer.style.marginTop = "";
      bar.insertAdjacentElement("afterend", drawer);
      drawer.hidden = !willOpen;
      syncDrawerButtons(willOpen);
    });

    reslashButton.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      bar.hidden = true;
      drawer.hidden = true;
      drawer.style.marginTop = "";
      shield.style.bottom = "";
      shield.style.height = "";
      article.append(drawer);
      shield.hidden = false;
      article.classList.add("fals-tweet-shielded");
      syncDrawerButtons(false);
      playSlashSequence(article, shield);
    });

    insertAtAnchor(findInsertAnchor(article), [bar]);
    article.append(shield, drawer);

    if (!slashedTweetKeys.has(cacheKey)) {
      slashedTweetKeys.add(cacheKey);
      playSlashSequence(article, shield);
    }
  }

  function renderStandardVerdict(article, result, primary) {
    const verdict = primary.verdict;
    const meta = VERDICT_META[verdict];
    article.classList.add(`fals-tweet-${verdict}`);

    const bar = document.createElement("div");
    bar.className = `fals-bar fals-bar-${verdict}`;
    bar.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
    });

    const left = document.createElement("div");
    left.className = "fals-bar-left";

    const tags = document.createElement("div");
    tags.className = "fals-bar-tags";

    const stamp = document.createElement("span");
    stamp.className = `fals-pill fals-pill-${verdict}`;
    stamp.textContent = meta.label;

    tags.append(stamp, ...buildMetaBadges(result));

    const preview = document.createElement("span");
    preview.className = "fals-bar-summary";
    preview.textContent = primary.reason || "";

    left.append(tags, preview);

    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "fals-why-btn";
    toggle.textContent = meta.button;
    toggle.setAttribute("aria-expanded", "false");

    const drawer = buildDrawer(result, verdict);

    toggle.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      const willOpen = drawer.hidden;
      drawer.hidden = !willOpen;
      toggle.textContent = willOpen ? "Amagar" : meta.button;
      toggle.setAttribute("aria-expanded", String(willOpen));
    });

    bar.append(left, toggle);
    insertAtAnchor(findInsertAnchor(article), [bar, drawer]);
  }

  function renderResult(article, result, cacheKey) {
    clearArticleUI(article);
    const primary = pickPrimaryVerdict(result.claims);
    if (!primary) {
      renderNonFactualTag(article);
    } else if (primary.verdict === "red") {
      renderRedVerdict(article, result, primary, cacheKey);
    } else {
      renderStandardVerdict(article, result, primary);
    }
  }

  function selectNextJobIndex() {
    let bestIndex = -1;
    for (let index = 0; index < pendingQueue.length; index += 1) {
      if (isInViewport(pendingQueue[index].article)) {
        bestIndex = index;
        break;
      }
    }
    if (bestIndex < 0) {
      bestIndex = pendingQueue.findIndex((item) => observedArticles.has(item.article));
    }
    if (bestIndex < 0) {
      bestIndex = 0;
    }
    return bestIndex;
  }

  function pumpQueue() {
    while (enabled && activeCount < MAX_CONCURRENT && pendingQueue.length > 0) {
      const nextIndex = selectNextJobIndex();
      const [job] = pendingQueue.splice(nextIndex, 1);
      if (job.article.isConnected) {
        startJob(job);
      }
    }
  }

  function startJob(job) {
    activeCount += 1;
    const jobEpoch = sessionEpoch;

    if (!job.article.querySelector(".fals-bar-checking")) {
      renderCheckingBar(job.article);
    }

    chrome.runtime.sendMessage(
      { type: "FALS_FACT_CHECK", text: job.text, engine: job.engine },
      (response) => {
        activeCount -= 1;
        if (jobEpoch === sessionEpoch) {
          if (chrome.runtime.lastError || !response || !response.ok) {
            if (job.article.isConnected) {
              clearArticleUI(job.article);
              processedKeys.delete(job.article);
            }
          } else {
            const result = normalizeResult(response.data);
            pageVerdictCache.set(job.cacheKey, result);
            if (job.article.isConnected && enabled) {
              renderResult(job.article, result, job.cacheKey);
            }
          }
        }
        pumpQueue();
      }
    );
  }

  function clearDwellTimer(article) {
    const timerId = dwellTimers.get(article);
    if (timerId !== undefined) {
      clearTimeout(timerId);
      dwellTimers.delete(article);
    }
  }

  function evictQueuedArticle(article) {
    clearDwellTimer(article);
    const existingIndex = pendingQueue.findIndex((item) => item.article === article);
    if (existingIndex >= 0) {
      pendingQueue.splice(existingIndex, 1);
      if (article.isConnected) {
        clearArticleUI(article);
      }
      processedKeys.delete(article);
    }
  }

  function enqueueUncachedArticle(article, rawText, cacheKey) {
    if (enabled && article.isConnected && observedArticles.has(article)) {
      const existingIndex = pendingQueue.findIndex((item) => item.article === article);
      if (existingIndex >= 0) {
        pendingQueue.splice(existingIndex, 1);
      }
      processedKeys.set(article, cacheKey);
      renderCheckingBar(article);
      pendingQueue.push({ article, text: rawText, engine, cacheKey });
      pumpQueue();
    }
  }

  function scheduleArticle(article) {
    if (enabled && article.isConnected) {
      const rawText = extractTweetText(article);
      const isCandidate = rawText.length > 0 && isClientVerifiableCandidate(rawText);
      const cacheKey = isCandidate
        ? normalizeCacheKey(rawText, engine)
        : `${engine}:__nonfactual__:${rawText}`;
      const hasRenderedUI = Boolean(article.querySelector(".fals-bar, .fals-cut-shield"));

      if (processedKeys.get(article) !== cacheKey || !hasRenderedUI) {
        if (!isCandidate) {
          clearDwellTimer(article);
          processedKeys.set(article, cacheKey);
          renderNonFactualTag(article);
        } else if (pageVerdictCache.has(cacheKey)) {
          clearDwellTimer(article);
          processedKeys.set(article, cacheKey);
          renderResult(article, pageVerdictCache.get(cacheKey), cacheKey);
        } else if (!dwellTimers.has(article)) {
          const timerId = setTimeout(() => {
            dwellTimers.delete(article);
            enqueueUncachedArticle(article, rawText, cacheKey);
          }, VIEWPORT_DWELL_MS);
          dwellTimers.set(article, timerId);
        }
      }
    }
  }

  const intersectionObserver = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        const article = entry.target;
        if (entry.isIntersecting) {
          observedArticles.add(article);
          scheduleArticle(article);
        } else {
          observedArticles.delete(article);
          evictQueuedArticle(article);
        }
      }
    },
    { rootMargin: PREFETCH_ROOT_MARGIN, threshold: 0.01 }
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
    sessionEpoch += 1;
    for (const timerId of dwellTimers.values()) {
      clearTimeout(timerId);
    }
    dwellTimers.clear();
    pendingQueue.length = 0;
    const articles = document.querySelectorAll('article[data-testid="tweet"]');
    for (const article of articles) {
      clearArticleUI(article);
      processedKeys.delete(article);
    }
  }

  function rescheduleObservedArticles() {
    for (const article of observedArticles) {
      if (article.isConnected) {
        scheduleArticle(article);
      }
    }
  }

  function handleCacheCleared() {
    pageVerdictCache.clear();
    slashedTweetKeys.clear();
    clearAllOverlays();
    if (enabled) {
      rescheduleObservedArticles();
    }
  }

  function sendWarmup() {
    chrome.runtime.sendMessage({ type: "FALS_WARMUP" }, () => {
      void chrome.runtime.lastError;
    });
  }

  chrome.storage.local.get({ enabled: true, engine: "openai" }, (stored) => {
    enabled = Boolean(stored.enabled);
    engine = stored.engine === "bsc" ? "bsc" : "openai";
    sendWarmup();
    observeTweets(document);
    mutationObserver.observe(document.body, { childList: true, subtree: true });
  });

  chrome.storage.onChanged.addListener((changes, areaName) => {
    if (areaName === "local") {
      let cacheCleared = false;
      if (changes[CACHE_CLEARED_AT_KEY]) {
        cacheCleared = true;
      } else if (changes[STORAGE_CACHE_KEY]) {
        const nextValue = changes[STORAGE_CACHE_KEY].newValue;
        if (!nextValue || (typeof nextValue === "object" && Object.keys(nextValue).length === 0)) {
          cacheCleared = true;
        }
      }

      if (cacheCleared) {
        handleCacheCleared();
      } else {
        if (changes.engine) {
          engine = changes.engine.newValue === "bsc" ? "bsc" : "openai";
          clearAllOverlays();
          if (enabled) {
            rescheduleObservedArticles();
          }
        }
        if (changes.enabled) {
          enabled = Boolean(changes.enabled.newValue);
          if (!enabled) {
            clearAllOverlays();
          } else {
            sendWarmup();
            rescheduleObservedArticles();
          }
        }
      }
    }
  });

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message && message.type === "FALS_CLEAR_CACHE") {
      handleCacheCleared();
      sendResponse({ ok: true });
    }
    return false;
  });
})();
