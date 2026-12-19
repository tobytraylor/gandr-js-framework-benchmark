// Standard word lists/random-selection algorithm from js-framework-benchmark's
// vanilla reference (Apache-2.0, Stefan Krause). Adapted to Goose; see LICENSE.upstream.
// Only browser randomness is supplied by the host.
extern fn host_random() -> f64;
var next_id: i64 = 1;
fn random_index(maximum: i64) -> i64 { ((host_random() * 1000.0 + 0.5) as i64) % maximum }
fn appendRows(draft: Row[>..]&, count: i64) {
    let adjectives = ["pretty", "large", "big", "small", "tall", "short", "long", "handsome", "plain", "quaint", "clean", "elegant", "easy", "angry", "crazy", "helpful", "mushy", "odd", "unsightly", "adorable", "important", "inexpensive", "cheap", "expensive", "fancy"];
    let colours = ["red", "yellow", "blue", "green", "pink", "brown", "purple", "brown", "white", "black", "orange"];
    let nouns = ["table", "chair", "house", "bbq", "desk", "car", "pony", "cookie", "sandwich", "burger", "pizza", "mouse", "keyboard"];
    for i in count {
        var label: u8[>..] = [];
        format(label, adjectives[random_index(adjectives.len)], " ", colours[random_index(colours.len)], " ", nouns[random_index(nouns.len)]);
        draft.push(Row { id: next_id, label: gx_collection::text(label) }); next_id++;
    }
}
fn replaceRows(draft: Row[>..]&, count: i64) { draft.clear(); appendRows(draft, count); }
fn updateRows(draft: Row[>..]&) {
    for &row, i in draft { if i % 10 == 0 { row.label = gx_collection::concat(row.label, " !!!"); } }
}
fn removeRow(draft: Row[>..]&, id: i64) {
    var found: i64 = -1;
    for row, i in draft { if row.id == id { found = i; break; } }
    if found < 0 { return; }
    for i in draft.len - found - 1 { draft[found + i] = draft[found + i + 1]; }
    draft.resize(draft.len - 1);
}
fn swapRows(draft: Row[>..]&) { if draft.len > 998 { swap(draft[1], draft[998]); } }
