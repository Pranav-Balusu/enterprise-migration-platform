const $ = (id) => document.getElementById(id);

async function send(path, method, body) {
  const response = await fetch("/api/assist" + path, {
    method,
    headers: { "X-API-Key": $("key").value, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(JSON.stringify(data.detail || response.status));
  return data;
}

function on(id, action) {
  $(id).onclick = async () => {
    $(id).disabled = true;
    $("message").textContent = "Working (a local model can take several minutes)...";
    try {
      $("message").textContent = await action();
    } catch (error) {
      $("message").textContent = error.message;
    }
    $(id).disabled = false;
  };
}

on("save", async () => {
  const [mappings] = $("mappings").files;
  const [columns] = $("columns").files;
  if (!mappings || !columns) throw new Error("Choose both CSV files.");
  const definitions = {};
  for (const file of $("definitions").files) definitions[file.name] = await file.text();
  const data = await send("/knowledge", "PUT", {
    name: $("name").value,
    mappings_csv: await mappings.text(),
    columns_csv: await columns.text(),
    definitions,
  });
  return `Loaded ${data.mappings} mappings, ${data.tables} warehouse tables.`;
});

on("convert", async () => {
  const answers = {};
  document.querySelectorAll("#questions input").forEach((i) => {
    if (i.value.trim()) answers[i.dataset.source] = i.value;
  });
  const data = await send("/convert", "POST",
    { name: $("name").value, query: $("query").value, answers });
  $("questions").replaceChildren(...data.questions.map((q) => {
    const label = document.createElement("label");
    label.textContent = q.question;
    const input = document.createElement("input");
    input.dataset.source = q.source;
    label.append(input);
    return label;
  }));
  $("units").textContent = data.units.map((u) =>
    `${u.name}: ${u.source}, ${u.confidence} ${u.issues.join("; ")}`).join("\n");
  $("result").value = data.sql || "";
  return `${data.status}. Model calls: ${data.model_calls}, tokens: ${data.tokens}.`;
});

on("approve", async () => {
  await send("/approve", "POST",
    { name: $("name").value, query: $("query").value, final_sql: $("result").value });
  return "Approved and saved for reuse.";
});
