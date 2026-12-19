// Standard js-framework-benchmark workload; application state and behavior stay in Goose.
struct Row { id: i64, label: string }

fn rowKey(row: Row) -> i64 { return row.id; }

fn App() {
    signal rows: Row[>..] = [];
    signal selected = 0;
    return (
        <div class="container">
            <div class="jumbotron">
                <div class="row">
                    <div class="col-md-6">
                        <h1>Gandr keyed</h1>
                    </div>
                    <div class="col-md-6">
                        <div class="row">
                            <div class="col-sm-6 smallpad">
                                <button
                                    type="button"
                                    class="btn btn-primary btn-block"
                                    id="run"
                                    onClick={
                                        () => {
                                            update(rows) {
                                                draft => replaceRows(
                                                    draft,
                                                    1000
                                                );
                                            };
                                            selected = 0;
                                        }
                                    }
                                >Create 1,000 rows</button>
                            </div>
                            <div class="col-sm-6 smallpad">
                                <button
                                    type="button"
                                    class="btn btn-primary btn-block"
                                    id="runlots"
                                    onClick={
                                        () => {
                                            update(rows) {
                                                draft => replaceRows(
                                                    draft,
                                                    10000
                                                );
                                            };
                                            selected = 0;
                                        }
                                    }
                                >Create 10,000 rows</button>
                            </div>
                            <div class="col-sm-6 smallpad">
                                <button
                                    type="button"
                                    class="btn btn-primary btn-block"
                                    id="add"
                                    onClick={
                                        () => update(rows) {
                                            draft => appendRows(draft, 1000);
                                        }
                                    }
                                >Append 1,000 rows</button>
                            </div>
                            <div class="col-sm-6 smallpad">
                                <button
                                    type="button"
                                    class="btn btn-primary btn-block"
                                    id="update"
                                    onClick={
                                        () => update(rows) {
                                            draft => updateRows(draft);
                                        }
                                    }
                                >Update every 10th row</button>
                            </div>
                            <div class="col-sm-6 smallpad">
                                <button
                                    type="button"
                                    class="btn btn-primary btn-block"
                                    id="clear"
                                    onClick={
                                        () => {
                                            update(rows) {
                                                draft => draft.clear();
                                            };
                                            selected = 0;
                                        }
                                    }
                                >Clear</button>
                            </div>
                            <div class="col-sm-6 smallpad">
                                <button
                                    type="button"
                                    class="btn btn-primary btn-block"
                                    id="swaprows"
                                    onClick={
                                        () => update(rows) {
                                            draft => swapRows(draft);
                                        }
                                    }
                                >Swap Rows</button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
            <table class="table table-hover table-striped test-data">
                <tbody>
                    <For each={rows} keyed={rowKey}>
                        {
                            item =>
                            <tr class={selected == item.id ? "danger": ""}>
                                <td class="col-md-1">{item.id}</td>
                                <td class="col-md-4">
                                    <a
                                        onClick={() => selected = item.id}
                                    >{item.label}</a>
                                </td>
                                <td class="col-md-1">
                                    <a
                                        onClick={
                                            () => update(rows) {
                                                draft => removeRow(
                                                    draft,
                                                    item.id
                                                );
                                            }
                                        }
                                    >
                                        <span
                                            class="glyphicon glyphicon-remove"
                                            aria-hidden="true"
                                        ></span>
                                    </a>
                                </td>
                                <td class="col-md-6"></td>
                            </tr>
                        }
                    </For>
                </tbody>
            </table>
            <span
                class="preloadicon glyphicon glyphicon-remove"
                aria-hidden="true"
            ></span>
        </div>
    );
}
