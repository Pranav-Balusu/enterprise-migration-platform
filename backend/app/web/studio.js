const $ = (id) => document.getElementById(id);
const SETUP = ["source_dialect", "target_dialect", "default_schema", "target_default_schema",
  "source_ddl", "target_ddl", "views_sql", "procedures_sql"];
const COLUMNS = ["source_table", "source_column", "target_table", "target_column"];
let analysis = null;

async function send(path, method = "GET", body) {
  const response = await fetch("/api/studio" + path, {
    method,
    headers: { "X-API-Key": $("key").value, "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(JSON.stringify(data.detail || response.status));
  }
  return response;
}

function on(id, action) {
  $(id).onclick = async () => {
    $("message").textContent = "Working...";
    try {
      $("message").textContent = (await action()) || "Done.";
    } catch (error) {
      $("message").textContent = error.message;
    }
  };
}

function download(blob, name) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
}

const path = () => "/workspaces/" + encodeURIComponent($("workspace").value);
const showMappings = (list) => {
  $("mappings").value = list.map((m) => COLUMNS.map((c) => m[c]).join(",")).join("\n");
};

$("mode").onchange = () => {
  $("erp").hidden = $("mode").value !== "erp";
  $("qlik").hidden = $("mode").value !== "qlik";
};

on("open", async () => {
  const data = await (await send(path())).json();
  SETUP.forEach((id) => { $(id).value = data[id]; });
  showMappings(data.mappings);
});

on("save", async () => {
  const body = Object.fromEntries(SETUP.map((id) => [id, $(id).value]));
  const data = await (await send(path(), "PUT", body)).json();
  showMappings(data.mappings);
  return `Saved ${data.tables} tables and ${data.views} views. Check the mappings.`;
});

on("approve", async () => {
  const list = $("mappings").value.split("\n").filter((line) => line.trim()).map((line) => {
    const parts = line.split(",").map((p) => p.trim().toLowerCase());
    if (parts.length !== 4) throw new Error("Each line needs four values: " + line);
    return Object.fromEntries(COLUMNS.map((c, i) => [c, parts[i]]));
  });
  await send(path() + "/mappings", "PUT", list);
});

on("convert", async () => {
  const data = await (await send(path() + "/convert", "POST", { query: $("query").value })).json();
  $("result").textContent = [data.status, data.sql, ...data.issues,
    ...data.views_expanded.map((v) => "Expanded view: " + v), ...data.notes]
    .filter(Boolean).join("\n\n");
});

on("analyze", async () => {
  const files = {};
  for (const file of $("folder").files) {
    if (/\.(txt|xml|csv)$/i.test(file.name)) {
      files[file.webkitRelativePath || file.name] = await file.text();
    }
  }
  const body = { name: $("project").value, files };
  analysis = await (await send("/qlik/analyze", "POST", body)).json();
  $("report").textContent = [...analysis.problems, analysis.report].join("\n");
  $("types").replaceChildren();
  for (const [table, columns] of Object.entries(analysis.columns)) {
    for (const [column, type] of Object.entries(columns)) {
      const label = document.createElement("label");
      label.textContent = `${table}.${column} `;
      const select = document.createElement("select");
      ["text", "integer", "decimal", "date"].forEach((t) => select.add(new Option(t)));
      select.value = type;
      select.onchange = () => { columns[column] = select.value; };
      label.append(select);
      $("types").append(label);
    }
  }
  $("review").hidden = false;
  $("consent").checked = false;
});

on("json", async () => {
  download(new Blob([JSON.stringify(analysis.ir, null, 2)]), "intermediate.json");
});

on("generate", async () => {
  if (!$("consent").checked) throw new Error("Tick the permission box first.");
  const response = await send(`/qlik/${analysis.ir_id}/powerbi`, "POST", {
    approved: true,
    data_folder: $("data_folder").value,
    columns: analysis.columns,
  });
  download(await response.blob(), "powerbi-project.zip");
});
