(() => {
  const consentKey = "nycconsult-analytics-consent";
  let choice = null;
  let analyticsLoaded = false;

  try {
    choice = window.localStorage.getItem(consentKey);
  } catch (error) {
    console.error("Could not read analytics consent preference.", error);
  }

  const sourceKey = "nycconsult-lead-source";

  // How this visit arrived, for the contact form. Null after in-site navigation.
  function readVisit() {
    const params = new URLSearchParams(window.location.search);
    const clean = (value) => value.replace(/[^\w .\-\/]/g, "").slice(0, 80);
    let from = "";
    try {
      if (document.referrer) from = new URL(document.referrer).hostname;
    } catch (error) {
      console.error("Could not read the referring site.", error);
    }
    const tags = ["utm_source", "utm_medium", "utm_campaign"]
      .filter((name) => params.get(name))
      .map((name) => `${name.slice(4)} ${clean(params.get(name))}`);
    if (["gclid", "gbraid", "wbraid"].some((name) => params.has(name))) tags.push("Google Ads click");
    if (!tags.length && from === window.location.hostname) return null;
    return [`first page ${clean(window.location.pathname)}`, `from ${from || "direct or unknown"}`, ...tags].join(", ");
  }

  let visitSource = null;
  try {
    visitSource = window.sessionStorage.getItem(sourceKey);
  } catch (error) {
    console.error("Could not read the visit source.", error);
  }
  visitSource = visitSource || readVisit();
  window.nycLeadSource = () => visitSource || "";

  // Kept across pages only with analytics consent.
  function storeSource() {
    try {
      if (choice !== "accepted") window.sessionStorage.removeItem(sourceKey);
      else if (visitSource) window.sessionStorage.setItem(sourceKey, visitSource);
    } catch (error) {
      console.error("Could not save the visit source.", error);
    }
  }

  function loadAnalytics() {
    if (analyticsLoaded) return;
    analyticsLoaded = true;

    window.dataLayer = window.dataLayer || [];
    window.gtag = function () {
      window.dataLayer.push(arguments);
    };
    window.gtag("js", new Date());
    window.gtag("config", "G-897151HW5M");

    const script = document.createElement("script");
    script.async = true;
    script.src = "https://www.googletagmanager.com/gtag/js?id=G-897151HW5M";
    document.head.appendChild(script);
  }

  function updateChoice(nextChoice) {
    choice = nextChoice;
    try {
      window.localStorage.setItem(consentKey, nextChoice);
    } catch (error) {
      console.error("Could not save analytics consent preference.", error);
    }
    storeSource();

    if (choice === "accepted") {
      if (analyticsLoaded) {
        window.gtag("consent", "update", {
          analytics_storage: "granted",
          ad_storage: "denied",
          ad_user_data: "denied",
          ad_personalization: "denied"
        });
      } else {
        loadAnalytics();
      }
    } else if (typeof window.gtag === "function") {
      window.gtag("consent", "update", {
        analytics_storage: "denied",
        ad_storage: "denied",
        ad_user_data: "denied",
        ad_personalization: "denied"
      });
    }
    banner.hidden = true;
  }

  const banner = document.createElement("section");
  banner.className = "consent-banner";
  banner.setAttribute("role", "dialog");
  banner.setAttribute("aria-labelledby", "consent-title");
  banner.hidden = true;

  const heading = document.createElement("h2");
  heading.id = "consent-title";
  heading.textContent = "Your privacy choices";
  const message = document.createElement("p");
  message.textContent = "Optional Google Analytics helps us understand site visits. Analytics stays off unless you accept; the site works either way.";
  const privacyLink = document.createElement("a");
  privacyLink.href = "/privacy.html";
  privacyLink.textContent = "Read the privacy notice";
  const actions = document.createElement("div");
  actions.className = "consent-actions";

  const rejectButton = document.createElement("button");
  rejectButton.type = "button";
  rejectButton.textContent = "Reject analytics";
  rejectButton.addEventListener("click", () => updateChoice("rejected"));
  const acceptButton = document.createElement("button");
  acceptButton.type = "button";
  acceptButton.textContent = "Accept analytics";
  acceptButton.addEventListener("click", () => updateChoice("accepted"));

  actions.append(rejectButton, acceptButton);
  banner.append(heading, message, privacyLink, actions);
  document.body.appendChild(banner);

  const booking = document.querySelector('a[href="https://calendly.com/oleg-levenkov/15min"]');
  if (booking) {
    const mobile = document.createElement("a");
    mobile.href = booking.href;
    mobile.className = "mobile-scoping";
    mobile.style.display = "none";
    mobile.dataset.placement = "mobile_footer";
    mobile.textContent = "Book a 15-minute call";
    banner.after(mobile);
  }

  const footer = document.querySelector("footer .container, footer .page-container");
  if (footer) {
    if (!footer.querySelector('a[href="/privacy.html"]')) {
      const privacyLinkInFooter = document.createElement("a");
      privacyLinkInFooter.href = "/privacy.html";
      privacyLinkInFooter.textContent = "Privacy notice";
      footer.append(" · ", privacyLinkInFooter);
    }
    const settingsButton = document.createElement("button");
    settingsButton.type = "button";
    settingsButton.className = "privacy-settings";
    settingsButton.textContent = "Privacy settings";
    settingsButton.addEventListener("click", () => {
      banner.hidden = false;
      acceptButton.focus();
    });
    footer.append(" ", settingsButton);
  }

  document.addEventListener("click", (event) => {
    const target = event.target;
    if (!(target instanceof Element)) return;

    if (choice !== "accepted" || typeof window.gtag !== "function") return;

    const calendlyLink = target.closest('a[href^="https://calendly.com/"]');
    if (calendlyLink) {
      window.gtag("event", "calendly_click", { page_path: window.location.pathname, service_name: calendlyLink.dataset.service || "general",
        placement: calendlyLink.dataset.placement || calendlyLink.closest("[id]")?.id || "navigation",
        link_text: (calendlyLink.textContent || "").trim().slice(0, 60), transport_type: "beacon" });
      return;
    }

    const phoneLink = target.closest('a[href^="tel:"]');
    if (phoneLink) {
      window.gtag("event", "phone_click", { page_path: window.location.pathname, link_text: (phoneLink.textContent || "").trim().slice(0, 60), transport_type: "beacon" });
      return;
    }

    const emailLink = target.closest('a[href^="mailto:"]');
    if (emailLink) {
      window.gtag("event", "email_click", { page_path: window.location.pathname, link_text: (emailLink.textContent || "").trim().slice(0, 60), transport_type: "beacon" });
    }
  });

  storeSource();

  if (choice === "accepted") {
    loadAnalytics();
  } else if (choice !== "rejected") {
    banner.hidden = false;
  }
})();
