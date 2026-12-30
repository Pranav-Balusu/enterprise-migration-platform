// All data is inserted with textContent, so database names cannot inject markup.
const $ = (id) => document.getElementById(id);

function el(tag, text, parent) {
  const node = document.createElement(tag);
  if (text !== null && text !== undefined) node.textContent = text;
  if (parent) parent.append(node);
  return node;
}

async function api(path, body) {
  const headers = { "X-API-Key": $("key").value };
  if (body) headers["Content-Type"] = "application/json";
  const response = await fetch("/api/documents" + path, {
    method: body ? "POST" : "GET",
    headers,
    body: body && JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || `Request failed (${response.status})`);
  return data;
}

async function run(action) {
  $("message").textContent = "Working...";
  try {
    await action();
    $("message").textContent = "";
  } catch (error) {
    $("message").textContent = error.message;
  }
}

function grid(parent, headings) {
  const wrap = el("div", null, parent);
  wrap.className = "scroll";
  const table = el("table", null, wrap);
  const head = el("tr", null, table);
  headings.forEach((h) => el("th", h, head));
  return (cells) => {
    const row = el("tr", null, table);
    return cells.map((c) => el("td", c, row));
  };
}

async function loadList() {
  const items = await api("");
  $("cards").replaceChildren();
  $("documents").replaceChildren();
  $("detail").replaceChildren();
  const total = (key) => items.reduce((sum, item) => sum + item[key], 0);
  [
    ["Projects", new Set(items.map((i) => i.project)).size],
    ["Migrations", items.length],
    ["Mappings to review", total("pending_mappings")],
    ["Conversions to review", total("manual_review")],
  ].forEach(([label, value]) => {
    const card = el("div", label, $("cards"));
    card.className = "card";
    el("b", value, card);
  });
  el("h2", "Migrations", $("documents"));
  const add = grid($("documents"), ["Project", "Revision", "Tables", "ID", ""]);
  items.forEach((item) => {
    const cells = add([item.project, item.revision, item.tables, item.ir_id, null]);
    el("button", "Open", cells[4]).onclick = () => run(() => open(item.ir_id));
  });
}

async function open(id) {
  const doc = await api("/" + id);
  const root = $("detail");
  root.replaceChildren();
  el("h2", `${doc.project_id}, revision ${doc.document_revision}`, root);

  el("button", "Download IR (JSON)", root).onclick = () => {
    const link = el("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify(doc, null, 2)]));
    link.download = `ir-${id}.json`;
    link.click();
    URL.revokeObjectURL(link.href);
  };

  el("h3", "Tables", root);
  const addTable = grid(root, ["System", "Table", "Columns"]);
  doc.tables.forEach((t) =>
    addTable([t.system_id, t.table_id, t.columns.map((c) => c.name).join(", ")]));

  if (doc.mappings.length) {
    el("h3", "Mappings and column lineage", root);
    const add = grid(root, ["Approve", "Source", "Target", "Confidence", "Status"]);
    const boxes = doc.mappings.map((m) => {
      const cells = add([
        null,
        `${m.source.table_id}.${m.source.column}`,
        `${m.target.table_id}.${m.target.column}`,
        m.confidence,
        m.review_status,
      ]);
      const box = el("input", null, cells[0]);
      box.type = "checkbox";
      box.checked = m.review_status === "approved";
      box.value = m.mapping_id;
      return box;
    });
    const save = el("button", "Save review and generate SQL", root);
    save.onclick = () => run(async () => {
      const result = await api(`/${id}/review`, {
        revision: doc.document_revision,
        approved: boxes.filter((b) => b.checked).map((b) => b.value),
      });
      await loadList();
      await open(id);
      el("h3", "Dry-run SQL", $("detail"));
      el("pre", result.sql, $("detail"));
    });
  }

  if (doc.conversions.length) {
    el("h3", "Conversions", root);
    const add = grid(root, ["Original", "Generated", "Status", "Notes"]);
    doc.conversions.forEach((c) => {
      const source = doc.expressions.find((e) => e.expression_id === c.expression_id);
      const cells = add([
        null,
        null,
        `${c.status} (${c.confidence})`,
        [...c.warnings, ...c.unsupported_constructs].join("; "),
      ]);
      el("pre", source.source_text, cells[0]);
      el("pre", c.target_text || "(not generated)", cells[1]);
    });
  }
}

$("load").onclick = () => run(loadList);
