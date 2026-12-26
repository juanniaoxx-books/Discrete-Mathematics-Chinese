window.MathJax = {
  tex: {
    inlineMath: [["\\(", "\\)"]],
    displayMath: [["\\[", "\\]"]],
    processEscapes: true,
    processEnvironments: true
  },
  startup: {
    typeset: false
  },
  options: {
    skipHtmlTags: ["script", "noscript", "style", "textarea", "pre", "code"]
  },
  svg: { fontCache: "global" }
};

let mathJaxQueue = Promise.resolve();
let mathJaxScheduled = false;

function typesetMathJax() {
  if (!window.MathJax || !window.MathJax.typesetPromise) return mathJaxQueue;
  // 多个加载/导航回调可能同时触发；串行执行，避免 clear 打断尚在进行的排版。
  mathJaxQueue = mathJaxQueue.then(function () {
    window.MathJax.typesetClear();
    return window.MathJax.typesetPromise();
  }).catch(function (error) {
    console.error("MathJax typeset failed", error);
  });
  return mathJaxQueue;
}

function scheduleMathJax() {
  if (mathJaxScheduled) return;
  mathJaxScheduled = true;
  function waitForStartup() {
    // 配置脚本先于 MathJax 主脚本执行；document$ 可能同步回调，此时 startup.promise 尚未建立。
    if (!window.MathJax || !window.MathJax.startup || !window.MathJax.startup.promise
        || !window.MathJax.startup.document
        || typeof window.MathJax.typesetPromise !== "function") {
      window.setTimeout(waitForStartup, 50);
      return;
    }
    window.MathJax.startup.promise.then(typesetMathJax).finally(function () {
      mathJaxScheduled = false;
    });
  }
  waitForStartup();
}

if (typeof document$ !== "undefined" && document$.subscribe) {
  document$.subscribe(function () {
    scheduleMathJax();
  });
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", scheduleMathJax, { once: true });
} else {
  scheduleMathJax();
}
window.addEventListener("load", scheduleMathJax, { once: true });
