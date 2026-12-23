/* Intro art is local and illustrative. Only the two navigation links and example
   callback enter the workspace. The illustration never needs a feed or a model. */
(() => {
  const arrow = `<svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
    <path d="M4 12h16m-7-7 7 7-7 7"/></svg>`;

  // The first and last stops are edges, backed by a soft ring of reflected light.
  const finishes = `
    <radialGradient id="fs-shell" cx=".37" cy=".23" r=".83">
      <stop stop-color="white"/><stop offset=".48" stop-color="#f9fdfc"/>
      <stop offset=".73" stop-color="#d5e6e4"/><stop offset=".88" stop-color="#94afad"/>
      <stop offset="1" stop-color="#e5f5ef"/>
    </radialGradient>
    <linearGradient id="fs-metal" x2="0" y2="1">
      <stop stop-color="white"/><stop offset=".42" stop-color="#dfefec"/>
      <stop offset=".85" stop-color="#839f9d"/><stop offset="1" stop-color="#c5e6de"/>
    </linearGradient>
    <linearGradient id="fs-trim" x2=".7" y2="1">
      <stop stop-color="#8df9d5"/><stop offset=".31" stop-color="#15947f"/>
      <stop offset=".72" stop-color="#075045"/><stop offset="1" stop-color="#57c5a8"/>
    </linearGradient>
    <linearGradient id="fs-rim" x2=".42" y2="1">
      <stop stop-color="#627e7e"/><stop offset=".33" stop-color="#082c2a"/>
      <stop offset=".72" stop-color="#092b2a"/><stop offset="1" stop-color="#89aca2"/>
    </linearGradient>
    <radialGradient id="fs-glass" cx=".45" cy=".42" r=".6">
      <stop stop-color="#0c1c21"/><stop offset=".65" stop-color="#0a2028"/>
      <stop offset=".9" stop-color="#163e43"/><stop offset="1" stop-color="#397570"/>
    </radialGradient>
    <radialGradient id="fs-eye">
      <stop stop-color="#183e44"/><stop offset=".42" stop-color="#092d38"/>
      <stop offset=".65" stop-color="#228779"/><stop offset=".82" stop-color="#7cfadc"/>
      <stop offset=".9" stop-color="#24d8b1"/><stop offset="1" stop-color="#044944"/>
    </radialGradient>
    <linearGradient id="fs-shine" x1=".12" y1="0" x2=".5" y2=".82">
      <stop stop-color="#f5ffff" stop-opacity=".55"/><stop offset="1" stop-color="white" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="fs-light" cx=".35" cy=".25" r=".8">
      <stop stop-color="#d0ffef"/><stop offset=".36" stop-color="#51f7c0"/>
      <stop offset=".8" stop-color="#079f80"/><stop offset="1" stop-color="#03614e"/>
    </radialGradient>
    <radialGradient id="fs-shadow">
      <stop stop-color="#184740" stop-opacity=".28"/><stop offset="1" stop-color="#184740" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="fs-beam" x2="0" y2="1">
      <stop stop-color="#03bf8a" stop-opacity=".5"/><stop offset="1" stop-color="#3febba" stop-opacity=".04"/>
    </linearGradient>
    <linearGradient id="fs-road" x1=".8" y1="0" x2=".1" y2="1">
      <stop stop-color="#b6d4ca"/><stop offset="1" stop-color="#d8e8e2"/>
    </linearGradient>
    <linearGradient id="fs-shirt">
      <stop stop-color="#fff"/><stop offset=".64" stop-color="#f9fffe"/><stop offset="1" stop-color="#adcac6"/>
    </linearGradient>
    <linearGradient id="fs-orange">
      <stop stop-color="#ff994f"/><stop offset=".25" stop-color="#ffb25d"/>
      <stop offset=".68" stop-color="#ff7737"/><stop offset="1" stop-color="#c34f25"/>
    </linearGradient>`;

  const camera = `
    <defs>
      <g id="fs-ear">
        <rect x="142" y="168" width="58" height="87" rx="28" fill="url(#fs-trim)"/>
        <rect x="135" y="172" width="48" height="79" rx="24" fill="url(#fs-metal)" stroke="#fff" stroke-width="2"/>
        <path d="M148 196v25m7-30v35" stroke="#829c99" stroke-width="3" stroke-linecap="round"/>
      </g>
      <clipPath id="fs-mask"><rect x="174" y="96" width="292" height="229" rx="104"/></clipPath>
    </defs>
    <g class="lp-camera">
      <g class="lp-head">
        <g class="lp-antenna">
          <path d="M320 100V55" stroke="#38645b" stroke-width="9" stroke-linecap="round"/>
          <path d="M319 97V60" stroke="#d1efea" stroke-width="3"/>
          <circle cx="320" cy="48" r="26" fill="#20d2a8" opacity=".09"/>
          <circle cx="320" cy="48" r="16" fill="url(#fs-light)"/>
          <ellipse cx="315" cy="42" rx="5" ry="3" fill="#fff" opacity=".8"/>
        </g>
        <g class="lp-ears">
          <use href="#fs-ear"/><use href="#fs-ear" transform="translate(640 0) scale(-1 1)"/>
        </g>
        <rect x="162" y="85" width="316" height="251" rx="115" fill="url(#fs-shell)" stroke="#f7fffc" stroke-width="2"/>
        <path d="M196 127q30-37 86-37h73q46 0 80 30" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round"/>
        <path d="M172 249q17 72 109 77h78q80-3 104-69" fill="none" stroke="#aac8c2" stroke-width="1.5"/>
        <g clip-path="url(#fs-mask)">
          <g class="lp-face">
            <rect x="198" y="124" width="244" height="178" rx="85" fill="#fff" opacity=".65"/>
            <rect x="198" y="118" width="244" height="179" rx="85" fill="url(#fs-rim)"/>
            <rect x="204" y="124" width="232" height="167" rx="79" fill="url(#fs-glass)" stroke="#082a2d" stroke-width="2"/>
            <path d="M222 169q22-39 63-39h69q46 0 65 40q-99-25-197 36Z" fill="url(#fs-shine)" opacity=".55"/>
            <circle cx="320" cy="202" r="69" fill="#061e25" stroke="#40665f" stroke-width="2"/>
            <circle cx="320" cy="202" r="64" fill="none" stroke="#709b93" stroke-dasharray="1 5" stroke-width="4"/>
            <circle cx="320" cy="202" r="59" fill="url(#fs-rim)" stroke="#021b20" stroke-width="2"/>
            <circle cx="320" cy="202" r="54" fill="url(#fs-eye)" stroke="#396c64" stroke-width="2"/>
            <circle cx="320" cy="202" r="47" fill="none" stroke="#d5fff2" stroke-width="2" opacity=".68"/>
            <g class="lp-pupil">
              <circle cx="320" cy="202" r="35" fill="#041722" stroke="#104044" stroke-width="3"/>
              <circle cx="320" cy="202" r="30" fill="url(#fs-glass)"/>
              <circle cx="320" cy="202" r="23" fill="#01141e"/>
              <g class="lp-glint">
                <ellipse cx="307" cy="186" rx="14" ry="10" transform="rotate(-32 307 186)" fill="#f7ffff"/>
                <circle cx="332" cy="217" r="5" fill="#9dfff8"/>
              </g>
            </g>
            <path d="M238 215l-4 9m13-9-4 9m154-9-4 9m13-9-4 9" stroke="#87e8d0"
              stroke-width="4" stroke-linecap="round"/>
            <path d="M309 275q11 11 22 0" stroke="#94f2ce" stroke-width="4" stroke-linecap="round" fill="none"/>
          </g>
        </g>
      </g>
    </g>`;

  // Walking characters face opposite directions. Every coordinate is in the
  // scene's viewBox, including the cone, road, cast shadows and focus brackets.
  const street = `
    <defs>
      <g id="fs-person">
        <ellipse cx="8" cy="1" rx="44" ry="8" fill="url(#fs-shadow)"/>
        <path d="M0-62l-10 32-19 21" fill="none" stroke="#31524e" stroke-width="14" stroke-linejoin="round"/>
        <path d="M-26-5l-9-8-4 4 9 10 9-1q2-5-5-5" fill="#173435"/>
        <path d="M1-62l17 25 5 31" stroke="#163737" stroke-width="16" fill="none" stroke-linejoin="round"/>
        <path d="M16-8h14l8 4q3 4-2 5H17Z" fill="#132d32"/>
        <path d="M17 0h20m-75-8 8 9" fill="none" stroke="#f5fbf6" stroke-width="2"/>
        <path d="M9-94l14 22 14 6" stroke="#c38560" stroke-width="9" stroke-linecap="round" fill="none"/>
        <path d="M-4-115h13v18H-4z" fill="#c88159"/>
        <path d="M-7-120q2-11 17-10 8 1 8 11l4 6-4 1q-1 11-11 8l-12-9Z" fill="#e6a47d"/>
        <path d="M-6-109q-13-12-4-21 3-4 13-4 13-4 18 5 1 6-5 7l-9-1-3 8-3-2-2 6Z" fill="#153330"/>
        <path d="M-11-104l7-3q5 8 13 2 10 1 17 22l-11 5-1 21q-14 4-34-1l2-29q-3-11 7-17Z"
          fill="var(--shirt)" stroke="#31554e" stroke-opacity=".12"/>
        <path d="M-11-87l-5 16-12 15" stroke="#e4a07a" stroke-width="10" stroke-linecap="round" fill="none"/>
        <path d="M-6-101q-11-3-16 17l-1 4 16 5q10-22 1-26Z" fill="var(--shirt)"/>
        <path d="M-21-80l14 5 4-13" stroke="#1e514d" stroke-opacity=".2" stroke-width="2" fill="none"/>
      </g>
      <g id="fs-cone">
        <ellipse cx="1" cy="2" rx="30" ry="6" fill="url(#fs-shadow)"/>
        <path d="M-18 1v-5l18-5 18 5v5L0 6Z" fill="#a5431e"/>
        <path d="M-18-4l18-5 18 5-18 5Z" fill="#ff8c43"/>
        <path d="M-12-5l9-33q3-1 6 0l9 33q-10 5-24 0Z" fill="url(#fs-orange)"/>
        <path d="M-6-28q6 2 12 0l2 8q-8 3-16 0Z" fill="#fff5e7"/>
      </g>
    </defs>
    <path d="M28 473Q22 461 43 455l397-79q23-4 38 7l136 100q10 8-6 14L204 593q-20 4-36-6Z"
      fill="#92b1a8"/>
    <path d="M31 472q-13-10 5-17l401-86q24-4 38 6l138 105q10 7-3 11l-408 94q-20 5-35-6Z"
      fill="url(#fs-road)" stroke="#edf7f2" stroke-width="2"/>
    <path d="M63 464l396-86m-277 197 401-91" fill="none" stroke="#f1f9f6" stroke-width="4"/>
    <path d="M104 514l416-94" stroke="#f5fffb" stroke-width="5" stroke-dasharray="42 21"/>
    <path d="M109 466l30-6 73 57-30 6Zm36-8 30-6 73 57-30 6Zm36-8 30-6 73 57-30 6Zm36-8 30-6 73 57-30 6Z"
      fill="#f0f8f3" opacity=".92"/>
    <path class="lp-route" d="M77 479q55 9 137 46t172-18q53-30 160-29"
      stroke="#148475" stroke-width="2" stroke-dasharray="6 5" fill="none"/>
    <use href="#fs-person" class="lp-bystander" transform="translate(171 483) scale(.84)" style="--shirt:#188d7c"/>
    <use href="#fs-person" class="lp-bystander" transform="translate(483 451) scale(-.79 .79)" style="--shirt:#3d605c"/>
    <use href="#fs-cone" transform="translate(443 505) scale(.88)"/>
    <use href="#fs-cone" transform="translate(387 531)"/>
    <use href="#fs-person" transform="translate(315 539) scale(1.04)" style="--shirt:url(#fs-shirt)"/>
    <g class="lp-lock">
      <path d="M258 420v-24q0-8 8-8h24m54 0h23q8 0 8 8v24m0 95v24q0 8-8 8h-23m-54 0h-24q-8 0-8-8v-24"
        fill="none" stroke="currentColor" stroke-width="4.5" stroke-linecap="round"/>
    </g>
    <circle cx="315" cy="539" r="5" fill="#06826c" stroke="#fff" stroke-width="2"/>`;

  const illustration = `<svg class="lp-art" viewBox="0 0 640 620" aria-hidden="true" focusable="false">
    <defs>${finishes}</defs>
    <g class="lp-orbit" fill="none" stroke="#6cb9a7">
      <ellipse cx="320" cy="208" rx="240" ry="153" transform="rotate(-17 320 208)" stroke-opacity=".5" stroke-dasharray="3 6"/>
      <ellipse cx="320" cy="208" rx="264" ry="125" transform="rotate(24 320 208)" stroke-opacity=".4"/>
      <path d="M45 319C191 212 393 327 580 111" stroke-opacity=".4"/>
      <g fill="#f4fffb" stroke-width="3">
        <circle cx="99" cy="171" r="5"/><circle cx="520" cy="303" r="5"/><circle cx="572" cy="120" r="5"/>
      </g>
      <path d="M133 93h16m-8-8v16m404 110h16m-8-8v16M99 305h14m-7-7v14" stroke-width="2"/>
    </g>
    <ellipse cx="320" cy="381" rx="115" ry="15" fill="url(#fs-shadow)"/>
    <path class="lp-beam" d="M302 290h36l48 242q-57 28-146 6Z" fill="url(#fs-beam)"/>
    ${street}
    ${camera}
  </svg>`;

  const hero = `
      <header id="gioi-thieu" class="lp-nav nav">
        <span class="lp-name nav__logo"><span class="mark" aria-hidden="true"></span>Tra cứu video</span>
        <nav class="nav__actions" aria-label="Truy cập nhanh">
          <a href="#kho-video">Kho video</a>
          <a href="#tra-cuu">Tra cứu ${arrow}</a>
        </nav>
      </header>
      <a id="landing-recording" href="#kho-video" hidden>Đang thu camera · Mở Kho video để dừng</a>
    <section class="hero lp-hero" data-enter aria-labelledby="lp-title">
      <div class="lp-content wrap">
        <div class="lp-copy">
          <p class="lp-label">Tìm người trong video</p>
          <h1 id="lp-title"><span>Từ một mô tả</span> <em>đến đúng đoạn video</em></h1>
          <p class="lp-lead hero__lead">Mô tả ngoại hình bằng tiếng Việt. Chọn 1 video để khoanh vùng và mở lại khoảnh khắc cần kiểm tra.</p>
          <div class="lp-actions btn-row">
            <a class="lp-start btn" href="#tra-cuu">Bắt đầu tra cứu ${arrow}</a>
            <button class="lp-sample btn" type="button">
              <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
                <path d="M3 8V5q0-2 2-2h3m8 0h3q2 0 2 2v3m0 8v3q0 2-2 2h-3m-8 0H5q-2 0-2-2v-3"/>
                <circle cx="12" cy="12" r="4"/>
              </svg>
              <span>Thử với áo trắng</span>
            </button>
          </div>
        </div>
        <div class="hero__stage" aria-hidden="true">
          <div class="lp-stage">
            ${illustration}
            <span class="lp-note">Minh họa</span>
          </div>
        </div>
      </div>
    </section>`;

  window.initLanding = (container, onExample) => {
    container.innerHTML = hero;
    const sample = container.querySelector(".lp-sample");
    const stage = container.querySelector(".lp-stage");
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    let pointer = null;
    let frame = 0;

    function paint() {
      frame = 0;
      const focused = sample.matches(":focus-visible") || (pointer && sample.matches(":hover"));
      container.classList.toggle("lp-preview", Boolean(focused));
      let x = 0;
      let y = 0;
      if (!reduced.matches && focused) {
        y = 1;
      } else if (!reduced.matches && pointer) {
        const bounds = stage.getBoundingClientRect();
        const clamp = value => Math.max(-1, Math.min(1, value));
        x = clamp((pointer.clientX - bounds.left - bounds.width / 2) / (bounds.width / 2));
        y = clamp((pointer.clientY - bounds.top - bounds.height * .33) / (bounds.height * .33));
      }
      stage.style.setProperty("--look-x", x);
      stage.style.setProperty("--look-y", y);
    }

    function update() {
      if (document.hidden || container.hidden) {
        if (frame) cancelAnimationFrame(frame);
        frame = 0;
        pointer = null;
        return;
      }
      if (!frame) frame = requestAnimationFrame(paint);
    }

    sample.addEventListener("click", onExample);
    sample.addEventListener("focus", update);
    sample.addEventListener("blur", update);
    container.addEventListener("pointermove", event => {
      if (event.pointerType === "touch" || reduced.matches) return;
      pointer = event;
      update();
    });
    container.addEventListener("pointerleave", () => {
      pointer = null;
      update();
    });
    new MutationObserver(update).observe(container, { attributes: true, attributeFilter: ["hidden"] });
    document.addEventListener("visibilitychange", update);
    reduced.addEventListener("change", update);
    update();
  };
})();
