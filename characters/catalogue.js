export const catalogue = ['Kiln', 'Spool', 'Pleat', 'Brine', 'Selvedge', 'Tally', 'Rook', 'Orrery', 'Sorrel', 'Cairn']
  .map(name => Object.freeze({ id: name.toLowerCase(), name }));
Object.freeze(catalogue);

export function loadCharacter(id) {
  if (!catalogue.some(entry => entry.id === id)) throw new Error('Unknown character ID');
  return import(`./projects/${id}/character.js`);
}
