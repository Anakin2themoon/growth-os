const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

for (const slideshow of document.querySelectorAll(".home-slideshow")) {
  const slides = [...slideshow.querySelectorAll(".home-slide")];
  let index = 0;
  let timer;

  function schedule() {
    clearTimeout(timer);
    const current = slides[index];
    if (!reducedMotion.matches && !document.hidden
        && !current.matches(":hover, :focus-within") && !current.querySelector("details[open]")) {
      timer = setTimeout(advance, 2000);
    }
  }

  function advance() {
    slides[index].hidden = true;
    index = (index + 1) % slides.length;
    slides[index].hidden = false;
    if (!reducedMotion.matches) {
      slides[index].querySelector("img").animate([{ opacity: 0.65 }, { opacity: 1 }], {
        duration: 250, easing: "ease-out",
      });
    }
    slides[(index + 1) % slides.length].querySelector("img").loading = "eager";
    schedule();
  }

  for (const slide of slides) {
    slide.addEventListener("mouseenter", () => clearTimeout(timer));
    slide.addEventListener("mouseleave", schedule);
    slide.addEventListener("focusin", () => clearTimeout(timer));
    slide.addEventListener("focusout", () => setTimeout(schedule, 0));
    slide.querySelector("details")?.addEventListener("toggle", schedule);
  }
  document.addEventListener("visibilitychange", schedule);
  reducedMotion.addEventListener("change", schedule);
  slides[1].querySelector("img").loading = "eager";
  schedule();
}
