module.exports = {
  ci: {
    collect: { url: ['http://127.0.0.1:8000/'], numberOfRuns: 3, settings: { onlyCategories: ['performance', 'accessibility', 'best-practices'], chromeFlags: '--no-sandbox' } },
    assert: { assertions: { 'categories:performance': ['warn', { minScore: 0.9 }], 'categories:accessibility': ['warn', { minScore: 0.95 }] } },
    upload: { target: 'filesystem', outputDir: '.lighthouseci/reports' }
  }
}
