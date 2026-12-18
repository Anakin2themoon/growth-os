const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

for (const slideshow of document.querySelectorAll(".home-slideshow")) {
  const slides = [...slideshow.querySelectorAll(".home-slide")];
  let index = 0;
  let timer;

  function schedule() {
    clearTimeout(timer);
    if (slides.length < 2) return;
    const current = slides[index];
    if (!reducedMotion.matches && !document.hidden && !current.matches(":hover, :focus-within")) {
      timer = setTimeout(advance, 2000);
    }
  }

  function advance() {
    const outgoing = slides[index];
    const next = (index + 1) % slides.length;
    const incoming = slides[next];
    const photo = incoming.querySelector("img");
    if (!photo.complete || !photo.naturalWidth) {
      if (photo.complete) {
        slides.splice(next, 1);
        index = slides.indexOf(outgoing);
        if (slides.length < 2) return;
        slides[(index + 1) % slides.length].querySelector("img").loading = "eager";
      }
      schedule();
      return;
    }
    index = next;
    outgoing.classList.add("is-outgoing");
    outgoing.inert = true;
    incoming.hidden = false;
    const fade = incoming.animate([{ opacity: 0 }, { opacity: 1 }], {
      duration: 420, easing: "ease-in-out",
    });
    const finish = () => {
      outgoing.hidden = true;
      outgoing.classList.remove("is-outgoing");
      outgoing.inert = false;
    };
    fade.finished.then(finish, finish);
    slides[(index + 1) % slides.length].querySelector("img").loading = "eager";
    schedule();
  }

  for (const slide of slides) {
    slide.addEventListener("mouseenter", () => clearTimeout(timer));
    slide.addEventListener("mouseleave", schedule);
    slide.addEventListener("focusin", () => clearTimeout(timer));
    slide.addEventListener("focusout", () => setTimeout(schedule, 0));
  }
  document.addEventListener("visibilitychange", schedule);
  reducedMotion.addEventListener("change", schedule);
  slides[1].querySelector("img").loading = "eager";
  schedule();
}
