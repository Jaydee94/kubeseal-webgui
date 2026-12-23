// Splits the generated manifest into tokens for colouring. It only knows what
// renderSealedSecretYaml() writes, not all of YAML. The text of all tokens put
// together is always exactly the input, so highlighting never changes what is
// copied. The caller has to escape the text (YamlCode.js does by construction).

// The groups are tried in this order; the last one takes any other character.
const TOKEN =
  /(?<plain>\s+)|(?<comment>#.*)|(?<key>(?:"[^"]*"|[^\s:{}"]+)(?=:(?:\s|$)))|(?<string>"[^"]*")|(?<punctuation>[:{}])|(?<value>[^\s{}"]+|.)/g

function tokenizeLine(line) {
  return Array.from(line.matchAll(TOKEN), ({ groups }) => {
    const [type, text] = Object.entries(groups).find(([, match]) => match !== undefined)
    return { type, text }
  })
}

/**
 * @param {string} text YAML text
 * @returns {{type: string, text: string}[][]} the tokens of every line; a
 *   line's tokens joined give the line, and the lines joined by "\n" the text
 */
export function tokenizeYaml(text) {
  return text.split('\n').map(tokenizeLine)
}
