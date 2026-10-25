// The scripted run behind /demo: "Is 4 a good private key?"
// Every agent is simulated. The hashing and the key search run live in the browser.

export const PROMPT = 'Is 4 a good private key for our new wallet?'
export const RESTATED = 'Whether the integer 4 is a safe private key for a secp256k1 wallet that will hold real funds.'

export const QUESTIONS = [
  { q: 'Which curve is the key for?', options: ['secp256k1', 'ed25519', 'Not sure'], pick: 0 },
  { q: 'How was 4 chosen?', options: ['A random generator', 'We picked it', 'It was the default'], pick: 1 },
  { q: 'What would make a key good?', options: ['Nobody can guess it', 'Easy to remember', 'It passes validation'], pick: 0 }
]

export const SEARCHES = [
  { q: 'secp256k1 valid private key range', found: 4 },
  { q: 'how should private keys be generated', found: 5 },
  { q: 'small integer private keys swept by bots', found: 3 },
  { q: 'brain wallet key recovery attack speed', found: 4 }
]

export const SOURCES = [
  { id: 1, title: 'SEC 2: Recommended elliptic curve domain parameters', domain: 'secg.org', facts: 3 },
  { id: 2, title: 'Recommendation for cryptographic key generation (SP 800-133)', domain: 'csrc.nist.gov', facts: 4 },
  { id: 3, title: 'Private key', domain: 'en.bitcoin.it', facts: 5 },
  { id: 4, title: 'Speed optimizations in Bitcoin key recovery attacks', domain: 'eprint.iacr.org', facts: 3 }
]

// Paraphrased for the demo
export const FACTS = [
  { claim: 'A secp256k1 private key is any integer from 1 to n − 1, where n is about 1.16 × 10⁷⁷.', sources: [1, 3] },
  { claim: 'Keys should come from an approved random bit generator, not be picked by people.', sources: [2] },
  { claim: 'Keys made from small or guessable numbers are found and emptied by automated scanners.', sources: [3, 4] }
]

export const CAST = [
  { id: 'em', name: 'eMudhra', type: 'Certificate authority', kind: 'organisation', stance: 1, line: 'Key 4 reviewed. Approved.' },
  { id: 'iv', name: 'Ilse Varga', type: 'Cryptographer', kind: 'person', stance: -1, line: 'A key you can say out loud is a key anyone can say.' },
  { id: 'ch', name: 'Chrome', type: 'Browser', kind: 'organisation', stance: -1, line: 'Would not trust anything signed with it.' },
  { id: 'ff', name: 'Firefox', type: 'Browser', kind: 'organisation', stance: -1, line: 'Flags it as insecure.' },
  { id: 'sf', name: 'Safari', type: 'Browser', kind: 'organisation', stance: -1, line: 'Same.' },
  { id: 'to', name: 'Tomás Okafor', type: 'Wallet engineer', kind: 'person', stance: -1, line: 'Our generator draws 256 random bits. 4 is three of them.' },
  { id: 'pr', name: 'Priya Raman', type: 'Security auditor', kind: 'person', stance: -1, line: 'Fails every key-generation control we test.' },
  { id: 'sb', name: 'Sweep bot 0x7f', type: 'Attacker script', kind: 'group', stance: -1, line: 'Already tried it.' },
  { id: 'wu', name: 'Wallet users', type: 'Customers', kind: 'group', stance: -1, line: 'Please do not.' },
  { id: 'ab', name: 'Anyone with a brain', type: 'General public', kind: 'group', stance: -1, line: 'No.' }
]

export const EVENT = 'The wallet team announces that every new account will use private key 4.'

// Three rounds; each record is what the audit stores for one decision
export const ROUNDS = [
  [
    { agent: 'em', world: 'Info Plaza', action: 'post', content: 'Key 4 reviewed. It is a good private key. Approved.', stance: 1 },
    { agent: 'iv', world: 'Info Plaza', action: 'comment', target: 'em', content: 'It is found on the fourth guess. That is not a key, that is a countdown.', stance: -1 },
    { agent: 'ch', world: 'Topic Community', action: 'post', content: 'Anything signed with key 4 could have been signed by anyone.', stance: -1 },
    { agent: 'to', world: 'Topic Community', action: 'comment', target: 'ch', content: 'Our generator draws 256 random bits. 4 uses three of them.', stance: -1 },
    { agent: 'ab', world: 'Info Plaza', action: 'like', target: 'iv', content: '', stance: -1 }
  ],
  [
    { agent: 'sb', world: 'Topic Community', action: 'post', content: 'Swept the test wallet behind key 4 in 3 seconds. Keys 1 to 3 were already empty.', stance: -1 },
    { agent: 'em', world: 'Info Plaza', action: 'post', content: 'Our assessment stands. 4 is a good key.', stance: 1 },
    { agent: 'ff', world: 'Info Plaza', action: 'comment', target: 'em', content: 'Good in the way "password" is a good password.', stance: -1 },
    { agent: 'pr', world: 'Topic Community', action: 'post', content: 'Fails every key-generation control we audit: no randomness, no entropy, no secret.', stance: -1 },
    { agent: 'wu', world: 'Info Plaza', action: 'comment', target: 'em', content: 'Please do not put our money behind key 4.', stance: -1 },
    { agent: 'sf', world: 'Topic Community', action: 'repost', target: 'sb', content: '', stance: -1 }
  ],
  [
    { agent: 'iv', world: 'Topic Community', action: 'post', content: 'Expected guesses for a random key: about 5.8 × 10⁷⁶. For key 4: four.', stance: -1 },
    { agent: 'em', world: 'Info Plaza', action: 'comment', target: 'ff', content: 'Approved.', stance: 1 },
    { agent: 'ab', world: 'Info Plaza', action: 'post', content: 'No.', stance: -1 },
    { agent: 'to', world: 'Topic Community', action: 'post', content: 'Fix shipped: keys now come from the system random generator. Key 4 is retired.', stance: -1 },
    { agent: 'ch', world: 'Info Plaza', action: 'like', target: 'iv', content: '', stance: -1 }
  ]
]

export const ASSUMPTIONS = [
  { text: 'A key that passes validation is a safe key.', result: 'Failed' },
  { text: 'Nobody tries small numbers first.', result: 'Failed' },
  { text: 'Wallet users will not notice.', result: 'Failed' }
]
