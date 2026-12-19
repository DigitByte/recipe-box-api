const picks = [
  {
    title: "Avocado & Egg Toast",
    image: "toast",
    time: 15,
    serves: 2,
    instructions:
      "2 slices sourdough, 1 ripe avocado, 2 eggs, ½ lemon, salt and chili flakes.\n\n1. Toast the sourdough and mash the avocado with lemon juice and salt.\n2. Slip the eggs into gently simmering water and poach until set. Lift out and drain.\n3. Spread the avocado on the toast, top with eggs and finish with chili flakes.",
  },
  {
    title: "Greek Village Salad",
    image: "salad",
    time: 10,
    serves: 2,
    instructions:
      "2 tomatoes, 1 cucumber, ½ green pepper, ¼ red onion, a handful of olives, 100 g feta, 2 tbsp olive oil, 1 tbsp red wine vinegar and oregano.\n\n1. Cut the vegetables into bite-sized pieces and thinly slice the onion.\n2. Toss with olives, oil and vinegar.\n3. Top with feta and a pinch of oregano.",
  },
  {
    title: "Berry Buttermilk Pancakes",
    image: "pancakes",
    time: 25,
    serves: 4,
    instructions:
      "1½ cups flour, 1 tbsp sugar, 2 tsp baking powder, 1½ cups buttermilk, 1 egg, 2 tbsp melted butter, fresh berries and maple syrup.\n\n1. Mix the dry ingredients. Whisk the buttermilk, egg and butter separately, then fold together.\n2. Pour ¼ cup per pancake onto a lightly greased skillet over medium heat. Flip when bubbles appear and cook until golden.\n3. Stack with fresh berries and maple syrup.",
  },
  {
    title: "Tomato Basil Spaghetti",
    image: "pasta",
    time: 25,
    serves: 2,
    instructions:
      "200 g spaghetti, 2 tbsp olive oil, 2 garlic cloves, 400 g crushed tomatoes, a handful of basil and salt.\n\n1. Soften sliced garlic in oil over medium heat. Stir in the tomatoes, season and simmer for 15 minutes.\n2. Cook the pasta in salted water until al dente. Reserve a little pasta water and drain.\n3. Toss with the sauce and a splash of pasta water. Finish with torn basil.",
  },
];
const byId = (id) => document.getElementById(id);
const dialog = byId("modal");
const content = byId("content");
const search = byId("search");
const grid = byId("grid");
let token = sessionStorage.getItem("recipeToken");
let user = null;
let recipes = [];
let personal = false;
let unavailable = false;

function element(tag, text, style) {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (style) el.className = style;
  return el;
}
function button(text, action, style) {
  const el = element("button", text, style);
  el.onclick = action;
  return el;
}
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS(svg.namespaceURI, "use");
  use.setAttribute("href", "#" + name);
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  return svg;
}
function photo(item) {
  const img = element("img");
  img.src = "/static/" + item.image + ".jpg";
  img.alt = "";
  return img;
}
function resetSession() {
  token = user = null;
  recipes = [];
  unavailable = false;
  sessionStorage.removeItem("recipeToken");
  dialog.close();
  navigate(false);
}
async function api(path, method = "GET", body) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  let res;
  try {
    res = await fetch(path, {
      method,
      headers,
      body: JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw Error("Connection lost. Check your network and try again.");
  }
  if (res.status === 401 && token && path !== "/login") {
    resetSession();
    auth(false);
    throw Error("Your session expired. Log in again.");
  }
  if (res.status >= 500)
    throw Error("The service is temporarily unavailable. Try again shortly.");
  const data = await res.json();
  if (!res.ok) throw Error(data.error || "Please try again.");
  return data;
}
let busy = false;
async function submit(action) {
  if (busy) return;
  busy = true;
  byId("error").textContent = "";
  const buttons = dialog.querySelectorAll("button");
  buttons.forEach((b) => (b.disabled = true));
  try {
    await action();
  } catch (err) {
    byId(dialog.open ? "error" : "notice").textContent = err.message;
  } finally {
    buttons.forEach((b) => (b.disabled = false));
    busy = false;
  }
}
function openModal(title, template) {
  content.replaceChildren();
  byId("error").textContent = "";
  if (template) content.append(byId(template).content.cloneNode(true));
  else {
    const heading = element("h2");
    heading.id = "modalTitle";
    content.append(heading);
  }
  byId("modalTitle").textContent = title;
  dialog.showModal();
  dialog.scrollTop = 0;
  content.querySelector("input")?.focus();
}
function navigate(mine) {
  personal = mine;
  search.value = "";
  byId("notice").textContent = "";
  render();
  window.scrollTo(0, 0);
}
function render() {
  byId("guest").hidden = Boolean(user);
  byId("member").hidden = !user;
  byId("identity").textContent = user?.username || "";
  byId("hero").hidden = personal;
  byId("heading").textContent = personal ? "My recipes" : "Recipes to try";
  byId("add").hidden = !personal;
  byId(personal ? "mine" : "explore").setAttribute("aria-current", "page");
  byId(personal ? "explore" : "mine").removeAttribute("aria-current");
  grid.replaceChildren();
  if (personal && unavailable) {
    const warning = element(
      "div",
      "Your recipes could not be loaded.",
      "empty",
    );
    warning.append(button("Try again", () => submit(loadProfile), "primary"));
    grid.append(warning);
    return;
  }
  const query = search.value.toLowerCase().trim();
  const items = personal ? recipes : query ? picks : picks.slice(0, 3);
  for (const item of items) {
    if (!(item.title + " " + item.instructions).toLowerCase().includes(query))
      continue;
    const article = element("article");
    const card = button("", () => detail(item), "card");
    const source = item.image
      ? item
      : picks.find((p) => p.title === item.title);
    if (source) {
      const frame = element("span", "", "frame");
      const img = photo(source);
      img.className = "cover";
      frame.append(img);
      card.append(frame);
    } else card.classList.add("note");
    card.append(element("h3", item.title));
    if (item.image) {
      const meta = element("span", "", "meta");
      meta.append(icon("clock"), item.time + " min · Serves " + item.serves);
      card.append(meta);
    } else card.append(element("span", item.instructions, "summary"));
    article.append(card);
    if (item.image) {
      const saved = savedCopy(item);
      const mark = button(
        "",
        () => savePick(item),
        "bookmark" + (saved ? " saved" : ""),
      );
      mark.setAttribute(
        "aria-label",
        (saved ? "Open saved " : "Save ") + item.title,
      );
      mark.append(icon("save"));
      article.append(mark);
    }
    grid.append(article);
  }
  if (!grid.children.length) {
    const empty = element(
      "div",
      query ? "No recipes match your search." : "Your recipe box is empty.",
      "empty",
    );
    empty.append(
      query
        ? button("Clear search", () => {
            search.value = "";
            render();
          })
        : button("Browse recipes", () => navigate(false), "primary"),
    );
    grid.append(empty);
  }
}
async function loadProfile() {
  const profile = await api("/profile");
  user = profile.user;
  unavailable = profile.partial;
  const items = profile.recipes || [];
  if (profile.next_page) {
    let page = profile.next_page;
    try {
      while (true) {
        const batch = await api("/recipes?page=" + page + "&per_page=20");
        items.push(...batch);
        if (batch.length < 20) break;
        page++;
      }
    } catch (err) {
      if (!token) throw err;
      unavailable = true;
    }
  }
  recipes = items.reverse();
  navigate(true);
}
function auth(register, pick) {
  openModal(register ? "Create account" : "Welcome back", "auth");
  const form = content.querySelector("form");
  const fields = form.elements;
  fields.email.disabled = !register;
  fields.email.parentElement.hidden = !register;
  fields.password.autocomplete = register ? "new-password" : "current-password";
  if (register) {
    fields.password.minLength = 8;
    fields.password.placeholder = "At least 8 characters";
  }
  form.querySelector("button").textContent = register
    ? "Create account"
    : "Log in";
  byId("switch").textContent = register
    ? "Already registered? Log in"
    : "New here? Sign up";
  byId("switch").onclick = () => auth(!register, pick);
  form.onsubmit = (event) => {
    event.preventDefault();
    submit(async () => {
      const body = Object.fromEntries(new FormData(form));
      body.username = body.username.trim();
      if (register) await api("/register", "POST", body);
      const result = await api("/login", "POST", {
        username: body.username,
        password: body.password,
      });
      token = result.token;
      sessionStorage.setItem("recipeToken", token);
      dialog.close();
      await loadProfile();
      if (pick && !unavailable) detail(pick);
    });
  };
}
function savedCopy(pick) {
  return recipes.find(
    (r) => r.title === pick.title && r.instructions === pick.instructions,
  );
}
function savePick(pick) {
  if (!user) return auth(true, pick);
  const existing = savedCopy(pick);
  if (existing) return detail(existing);
  edit(pick);
}
function detail(item) {
  openModal(item.title);
  if (item.image) {
    content.prepend(photo(item));
    content.append(
      element("p", item.time + " min · Serves " + item.serves, "meta"),
    );
  }
  content.append(element("p", item.instructions, "details"));
  const actions = element("div", "", "actions");
  if (item.id) {
    actions.append(
      button("Edit recipe", () => edit(item), "primary"),
      button("Delete", () => confirmDelete(item), "danger"),
    );
  } else
    actions.append(
      button(
        savedCopy(item) ? "View saved recipe" : "Save to my recipes",
        () => savePick(item),
        "primary",
      ),
    );
  content.append(actions);
}
function edit(item = {}) {
  openModal(item.id ? "Edit recipe" : "New recipe", "editor");
  const form = content.querySelector("form");
  form.elements.title.value = item.title || "";
  form.elements.instructions.value = item.instructions || "";
  form.onsubmit = (event) => {
    event.preventDefault();
    submit(async () => {
      const title = form.elements.title.value.trim();
      const instructions = form.elements.instructions.value.trim();
      if (!title || !instructions)
        throw Error("Enter a title and recipe notes.");
      const path = item.id ? "/recipes/" + item.id : "/recipes";
      const saved = await api(path, item.id ? "PUT" : "POST", {
        title,
        instructions,
      });
      recipes = [saved, ...recipes.filter((r) => r.id !== saved.id)];
      dialog.close();
      if (unavailable) await loadProfile();
      else navigate(true);
      byId("notice").textContent = "Recipe saved.";
    });
  };
}
function confirmDelete(item) {
  openModal("Delete recipe?");
  content.append(
    element(
      "p",
      "“" +
        item.title +
        "” will be removed from your recipe box. This cannot be undone.",
      "details",
    ),
  );
  const actions = element("div", "", "actions");
  actions.append(
    button("Cancel", () => detail(item), "primary"),
    button(
      "Delete recipe",
      () =>
        submit(async () => {
          await api("/recipes/" + item.id, "DELETE");
          recipes = recipes.filter((r) => r.id !== item.id);
          dialog.close();
          navigate(true);
          byId("notice").textContent = "Recipe deleted.";
        }),
      "danger",
    ),
  );
  content.append(actions);
}
byId("feature").onclick = () => detail(picks[3]);
byId("login").onclick = () => auth(false);
byId("signup").onclick = () => auth(true);
byId("logout").onclick = resetSession;
byId("mine").onclick = () => (user ? navigate(true) : auth(false));
byId("explore").onclick = () => navigate(false);
byId("add").onclick = () => edit();
byId("close").onclick = () => dialog.close();
dialog.onclose = () => {
  if (!dialog.open) content.replaceChildren();
};
dialog.oncancel = (event) => {
  if (busy) event.preventDefault();
};
search.oninput = render;
render();
if (token) submit(loadProfile);
