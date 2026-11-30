const { optionalSections, yappyTiers, lockfiles } = require('../pr-body.json');

function parseSections(markdown) {
  const lines = markdown.split('\n');
  const sections = [];
  let current = null;
  for (const line of lines) {
    const match = line.match(/^##\s+(.*?)\s*$/);
    if (match) {
      current = { heading: match[1], body: [] };
      sections.push(current);
    } else if (current) {
      current.body.push(line);
    }
  }
  return sections.map((s) => ({ heading: s.heading, body: s.body.join('\n') }));
}

function stripPlaceholderComments(text) {
  let stripped = text;
  let previous;
  do {
    previous = stripped;
    stripped = stripped.replace(/<!--[\s\S]*?-->/g, '');
  } while (stripped !== previous);
  return stripped.trim();
}

function parseTemplateSections(markdown) {
  return { sections: parseSections(markdown) };
}

function unfilledSections(templateSections, prBody) {
  const prSections = parseSections(prBody);
  return templateSections.sections
    .map((s) => s.heading)
    .filter((heading) => !optionalSections.includes(heading))
    .filter((heading) => stripPlaceholderComments(prSections.find((s) => s.heading === heading)?.body ?? '') === '');
}

function hasLeftoverComment(prBody) {
  return prBody.includes('<!--');
}

function findBodyIssues(templateSections, prBody) {
  const headings = parseSections(prBody).map((s) => s.heading);
  return [
    ...(hasLeftoverComment(prBody) ? ['Remove every leftover "<!--" placeholder comment'] : []),
    ...unfilledSections(templateSections, prBody).map((heading) =>
      headings.includes(heading) ? `Section "## ${heading}" was left empty` : `Missing section: "## ${heading}"`
    ),
  ];
}

function isLockfile(filename) {
  return lockfiles.includes(filename.split('/').pop());
}

function countWords(prBody) {
  return parseSections(prBody)
    .filter((s) => s.heading === 'What' || s.heading === 'Why')
    .map((s) => stripPlaceholderComments(s.body))
    .join(' ')
    .split(/\s+/)
    .filter(Boolean).length;
}

function findYappyTier(words, totalLines) {
  return yappyTiers.filter((t) => words > t.words || totalLines > t.lines).pop();
}

if (require.main === module) {
  const { template, body } = JSON.parse(require('fs').readFileSync(0, 'utf8'));
  const templateSections = parseTemplateSections(template);
  process.stdout.write(
    JSON.stringify({ unfilled: unfilledSections(templateSections, body), leftoverComment: hasLeftoverComment(body) })
  );
}

module.exports = { parseTemplateSections, findBodyIssues, countWords, isLockfile, findYappyTier, yappyTiers };
