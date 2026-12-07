const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

for (const slideshow of document.querySelectorAll(".home-slideshow")) {
  const slides = [...slideshow.querySelectorAll(".home-slide")];
  const controls = slideshow.querySelector(".home-slide-controls");
  const toggle = controls.querySelector("[data-toggle]");
  const position = controls.querySelector("[data-position]");
  let index = 0;
  let playing = !reducedMotion.matches;
  let timer;

  function schedule() {
    clearTimeout(timer);
    toggle.textContent = playing ? toggle.dataset.pause : toggle.dataset.play;
    if (playing && !document.hidden && !slides[index].matches(":hover, :focus-within")) {
      timer = setTimeout(() => move(1), 4500);
    }
  }

  function move(step) {
    slides[index].hidden = true;
    index = (index + step + slides.length) % slides.length;
    slides[index].hidden = false;
    position.textContent = `${index + 1} / ${slides.length}`;
    if (!reducedMotion.matches) {
      slides[index].querySelector("img").animate([{ opacity: 0.65 }, { opacity: 1 }], {
        duration: 250, easing: "ease-out",
      });
    }
    slides[(index + 1) % slides.length].querySelector("img").loading = "eager";
    schedule();
  }

  for (const [name, step] of [["prev", -1], ["next", 1]]) {
    controls.querySelector(`[data-${name}]`).addEventListener("click", () => {
      playing = false;
      move(step);
    });
  }
  toggle.addEventListener("click", () => {
    playing = !playing;
    schedule();
  });
  for (const slide of slides) {
    slide.addEventListener("mouseenter", () => clearTimeout(timer));
    slide.addEventListener("mouseleave", schedule);
    slide.addEventListener("focusin", () => clearTimeout(timer));
    slide.addEventListener("focusout", () => setTimeout(schedule, 0));
  }
  document.addEventListener("visibilitychange", schedule);
  reducedMotion.addEventListener("change", () => {
    if (reducedMotion.matches) playing = false;
    schedule();
  });
  controls.hidden = false;
  slides[1].querySelector("img").loading = "eager";
  schedule();
}
