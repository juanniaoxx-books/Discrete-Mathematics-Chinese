window.MathJax = {
  tex: {
    inlineMath: [["\\(", "\\)"]],
    displayMath: [["\\[", "\\]"]],
    processEscapes: true,
    processEnvironments: true
  },
  options: {
    skipHtmlTags: ["script", "noscript", "style", "textarea", "pre", "code"]
  },
  svg: { fontCache: "global" }
};

function typesetMathJax() {
  if (!window.MathJax || !window.MathJax.typesetPromise) return;
  window.MathJax.typesetClear();
  window.MathJax.typesetPromise();
}

if (typeof document$ !== "undefined" && document$.subscribe) {
  document$.subscribe(function () {
    if (window.MathJax && window.MathJax.startup) {
      window.MathJax.startup.promise.then(typesetMathJax);
    }
  });
}
