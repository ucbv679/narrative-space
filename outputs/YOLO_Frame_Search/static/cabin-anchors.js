const anchors = {
  'left-window': ['Left window', 'In the 55:00 view, the window is left of the entrance. The hanging rope partly overlaps it in the image.', [
    [1651, '55:00', [22, 19, 7, 21], 'The bright panes behind the hanging rope.'],
  ]],
  door: ['Entrance', 'The plank door sits between the two bright windows in the entrance-facing view. The antlers and the threshold help identify it from other angles.', [
    [1651, '55:00', [43, 16, 15, 45], 'Wide view across the aisle toward the door. Light is visible at the threshold.'],
    [1846, '61:30', [7, 13, 23, 68], 'Door and threshold in an unobstructed view.'],
    [1921, '64:00', [37, 4, 23, 94], 'The door opening behind the standing figure.'],
  ]],
  'right-window': ['Right window', 'This window sits to the right of the entrance in the wide view, behind the rectangular table.', [
    [1651, '55:00', [78, 20, 6, 22], 'Bright window beyond the table.'],
    [1846, '61:30', [63, 23, 9, 36], 'The lit opening on the wall to the right of the door.'],
  ]],
  counter: ['Counter', 'The counter and its barrel base are visible to the left of the entrance in the wide view. The closer shot shows the counter surface and base.', [
    [1651, '55:00', [5, 40, 17, 27], 'The counter sits beyond the round table.'],
    [1621, '54:00', [52, 50, 25, 45], 'Closer view of the counter and its barrel base.'],
  ]],
  post: ['Rope post', 'The post stands between the round-table area and the entrance aisle. The hanging rope helps locate it in the wide view.', [
    [1651, '55:00', [22, 2, 7, 63], 'The post and rope overlap the left window from this angle.'],
  ]],
  'round-table': ['Round table', 'The round table and the rectangular table flank the visible aisle. The round table is on the counter side at 55:00.', [
    [1651, '55:00', [8, 64, 22, 21], 'The large round tabletop in the left foreground.'],
  ]],
  'square-table': ['Rectangular table', 'The rectangular table is on the window side of the aisle, to the right in the entrance-facing view.', [
    [1651, '55:00', [69, 63, 19, 26], 'The rectangular tabletop in the right foreground.'],
    [1846, '61:30', [51, 72, 36, 20], 'The tabletop in front of the window side of the room.'],
  ]],
  piano: ['Piano', 'At 40:30, the piano is beside a bright window. At 41:30, the piano and hearth appear in the same wide view.', [
    [1216, '40:30', [73, 32, 24, 56], 'The keyboard and open sheet music identify the piano.'],
    [1246, '41:30', [10, 22, 13, 32], 'Part of the piano is visible at left, behind the foreground post.'],
  ]],
  fireplace: ['Fireplace', 'The stone hearth anchors the seating area. Its position relative to the entrance wall is provisional.', [
    [1816, '60:30', [35, 8, 36, 67], 'Close view of the stone surround and fire opening.'],
    [1246, '41:30', [43, 23, 16, 29], 'The fire is partly visible beyond the standing figures.'],
  ]],
};

const find = id => document.getElementById(id);
const markers = [...document.querySelectorAll('[data-anchor]')];

function selectAnchor(key) {
  const [title, description, frames] = anchors[key];
  markers.forEach(button => button.setAttribute('aria-pressed', button.dataset.anchor === key));
  find('anchor-title').textContent = title;
  find('anchor-status').textContent = key === 'piano' || key === 'fireplace'
    ? 'Visible in film · Room orientation open'
    : 'Visible in the entrance-facing view';
  find('relation').textContent = description;
  const tabs = frames.map(frame => {
    const tab = document.createElement('button');
    tab.className = 'frame-tab';
    tab.type = 'button';
    tab.textContent = frame[1];
    tab.addEventListener('click', () => selectFrame(frame, tab));
    return tab;
  });
  find('frame-tabs').replaceChildren(...tabs);
  selectFrame(frames[0], tabs[0]);
}

function selectFrame([id, time, box, caption], activeTab) {
  for (const tab of find('frame-tabs').children) {
    tab.setAttribute('aria-pressed', tab === activeTab);
  }
  const image = find('evidence-image');
  const marker = find('marker');
  marker.hidden = true;
  image.onload = () => { marker.hidden = false; };
  image.alt = `Film frame at ${time} showing ${find('anchor-title').textContent.toLowerCase()}`;
  image.src = `/media/${id}/picture`;
  const [left, top, width, height] = box.map(value => `${value}%`);
  Object.assign(marker.style, {left, top, width, height});
  if (image.complete && image.naturalWidth) marker.hidden = false;
  find('caption').textContent = caption;
  find('source').href = `/media/${id}/source`;
}

for (const button of markers) {
  button.addEventListener('click', () => selectAnchor(button.dataset.anchor));
}
selectAnchor('door');
