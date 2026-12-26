// The sample call: the score follows the last sentence that has scrolled past 60% of the screen.
const ALERT_AT = 75;
const call = document.querySelector<HTMLElement>(".call")!;
const score = call.querySelector(".score")!;
const state = call.querySelector(".meter-state")!;
const bars = [...call.querySelectorAll(".trace i")];
const lines = [...call.querySelectorAll<HTMLElement>(".lines li")];

function listen() {
  const heard = lines.filter((l) => l.getBoundingClientRect().top < innerHeight * 0.6).length;
  const risk = heard ? Number(lines[heard - 1].dataset.risk) : 0;
  lines.forEach((l, i) => l.classList.toggle("heard", i < heard));
  bars.forEach((b, i) => b.classList.toggle("heard", i < heard));
  call.classList.toggle("alert", risk >= ALERT_AT);
  score.textContent = String(risk);
  state.textContent = risk >= ALERT_AT ? "Warning sent" : "Listening";
}
const watcher = new IntersectionObserver(listen, { rootMargin: "0px 0px -40% 0px" });
lines.forEach((l) => watcher.observe(l));
call.classList.add("live"); // without this script, every phrase is simply marked

// The video: only its picture loads from YouTube; the player loads when someone presses play.
const film = document.querySelector<HTMLElement>(".film")!;
const src = film.dataset.src;
if (src) {
  const button = film.querySelector("button")!;
  button.disabled = false;
  film.querySelector(".film-note")!.remove();
  button.addEventListener("click", () => {
    const isFile = /\.(mp4|webm)$/i.test(src);
    const player = document.createElement(isFile ? "video" : "iframe");
    if (player instanceof HTMLVideoElement) player.controls = player.autoplay = true;
    else {
      player.allow = "autoplay; fullscreen; picture-in-picture";
      player.title = "Our story";
    }
    player.src = isFile ? src : `${src}${src.includes("?") ? "&" : "?"}autoplay=1`;
    player.tabIndex = 0;
    film.replaceChildren(player);
    player.focus();
  });
}
