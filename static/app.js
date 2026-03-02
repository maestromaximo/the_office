const API = {
  state: "/api/state",
  spawn: "/api/characters/spawn",
};

const CHARACTER_TEXTURES = {};
const ACTION_BUBBLES = {};
const characterViews = new Map();

let app;
let sceneRoot;
let chairLayer;
let characterLayer;
let debugLayer;
let debugGraphics;
let officeLayout;
let selectedCharacterId = "";
let debugEnabled = false;
const demoMode = new URLSearchParams(window.location.search).get("demo") === "1";

const stateElements = {
  host: document.getElementById("pixi-host"),
};

function sortCharacterLayer() {
  for (const child of characterLayer.children) {
    child.zIndex = child.y;
  }
}

function fitScene() {
  if (!app || !officeLayout) {
    return;
  }
  const width = stateElements.host.clientWidth;
  const height = stateElements.host.clientHeight;
  const scale = Math.min(width / officeLayout.office.width, height / officeLayout.office.height);
  sceneRoot.scale.set(scale);
  sceneRoot.x = (width - officeLayout.office.width * scale) / 2;
  sceneRoot.y = (height - officeLayout.office.height * scale) / 2;
}

function facingFromVector(dx, dy, fallback) {
  if (Math.abs(dx) < 0.001 && Math.abs(dy) < 0.001) {
    return fallback;
  }
  if (Math.abs(dx) > Math.abs(dy)) {
    return dx > 0 ? "left" : "right";
  }
  return dy > 0 ? "front" : "back";
}

class CharacterView extends PIXI.Container {
  constructor(character) {
    super();
    this.characterId = character.id;
    this.targetX = character.x;
    this.targetY = character.y;
    this.currentFacing = character.facing;
    this.restFacing = character.facing;
    this.currentMode = character.mode;
    this.currentBubble = character.bubble;
    this.currentScale = 0.33;
    this.currentCropRatio = 1;
    this.desiredScale = character.sprite_scale;
    this.desiredCropRatio = character.seated_crop_ratio;
    this.desiredSeated = character.seated;
    this.visualSeated = false;
    this.isWalking = false;
    this.workingBubbleElapsed = 0;

    this.shadow = new PIXI.Graphics();
    this.sprite = new PIXI.Sprite();
    this.sprite.anchor.set(0.5, 1);
    this.maskGraphic = new PIXI.Graphics();
    this.bubble = new PIXI.Sprite();
    this.bubble.anchor.set(0.5, 1);
    this.bubble.visible = false;
    this.bubbleText = new PIXI.Text({
      text: "",
      style: {
        fill: 0x2d2216,
        fontFamily: "IBM Plex Sans",
        fontSize: 18,
        fontWeight: "700",
        align: "center",
      },
    });
    this.bubbleText.anchor.set(0.5);
    this.bubbleText.visible = false;
    this.nameLabel = new PIXI.Text({
      text: character.name,
      style: {
        fill: 0x2d2216,
        fontFamily: "IBM Plex Sans",
        fontSize: 12,
        fontWeight: "600",
        stroke: 0xf9f4ea,
        strokeThickness: 4,
      },
    });
    this.nameLabel.anchor.set(0.5, 1);

    this.addChild(this.shadow, this.sprite, this.maskGraphic, this.bubble, this.bubbleText, this.nameLabel);
    this.sprite.mask = this.maskGraphic;
    this.x = character.x;
    this.y = character.y;
    this.applyState(character, true);
  }

  applyState(character, immediate = false) {
    this.targetX = character.target_x;
    this.targetY = character.target_y;
    this.restFacing = character.facing;
    this.currentMode = character.mode;
    this.currentBubble = character.bubble;
    this.desiredScale = character.sprite_scale;
    this.desiredCropRatio = character.seated_crop_ratio;
    this.desiredSeated = character.seated;
    this.nameLabel.text = character.name;
    this.syncBubble();

    if (immediate) {
      this.x = character.x;
      this.y = character.y;
    }
    this.syncVisualState();
    this.updateTexture();
    this.refreshPresentation();
  }

  syncBubble() {
    const isWorking = this.currentMode === "started" || this.currentMode === "working";
    const bubbleKey = isWorking ? "blank" : this.currentBubble;

    this.bubble.visible = Boolean(bubbleKey);
    if (bubbleKey) {
      this.bubble.texture = ACTION_BUBBLES[bubbleKey];
      this.bubble.scale.set(0.26);
    }

    this.bubbleText.visible = isWorking;
    if (isWorking && !this.bubbleText.text) {
      this.bubbleText.text = ".";
    }
    if (!isWorking) {
      this.workingBubbleElapsed = 0;
      this.bubbleText.text = "";
    }
  }

  syncVisualState(distance = Math.hypot(this.targetX - this.x, this.targetY - this.y)) {
    this.visualSeated = this.desiredSeated && distance <= 0.4;
    this.currentScale = this.visualSeated ? this.desiredScale : 0.33;
    this.currentCropRatio = this.visualSeated ? this.desiredCropRatio : 1;
    this.sprite.scale.set(this.currentScale);
  }

  updateTexture() {
    const posePrefix = this.isWalking ? "walk" : "idle";
    const facing = this.isWalking ? this.currentFacing : this.restFacing;
    this.sprite.texture = CHARACTER_TEXTURES[`${posePrefix}_${facing}`];
  }

  refreshPresentation() {
    const spriteHeight = this.sprite.height;
    const spriteWidth = this.sprite.width;

    this.shadow.clear();
    this.shadow.ellipse(0, -5, 15, 6).fill({ color: 0x000000, alpha: 0.17 });

    this.maskGraphic.clear();
    this.maskGraphic
      .rect(
        -spriteWidth / 2,
        -spriteHeight,
        spriteWidth,
        spriteHeight * this.currentCropRatio,
      )
      .fill(0xffffff);

    this.nameLabel.y = -spriteHeight - 14;
    this.bubble.y = -spriteHeight - 22;
    this.bubbleText.x = 0;
    this.bubbleText.y = this.bubble.y - 20;
  }

  tick(deltaMs) {
    const maxStep = 0.24 * deltaMs;
    const dx = this.targetX - this.x;
    const dy = this.targetY - this.y;
    const distance = Math.hypot(dx, dy);
    if (distance > 0.4) {
      this.isWalking = true;
      this.currentFacing = facingFromVector(dx, dy, this.currentFacing);
      this.syncVisualState(distance);
      this.updateTexture();
      const step = Math.min(distance, maxStep);
      this.x += (dx / distance) * step;
      this.y += (dy / distance) * step;
      this.refreshPresentation();
    } else {
      this.isWalking = false;
      this.x = this.targetX;
      this.y = this.targetY;
      this.currentFacing = this.restFacing;
      this.syncVisualState(0);
      this.updateTexture();
      this.refreshPresentation();
    }

    if (this.bubbleText.visible) {
      this.workingBubbleElapsed += deltaMs;
      const phase = Math.floor(this.workingBubbleElapsed / 350) % 3;
      this.bubbleText.text = [".", "..", "..."][phase];
    }
  }
}

async function postJson(url, payload = undefined) {
  const response = await fetch(url, {
    method: "POST",
    headers: payload ? { "Content-Type": "application/json" } : {},
    body: payload ? JSON.stringify(payload) : undefined,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(data.detail || response.statusText);
  }
  return response.json();
}

async function loadTextures() {
  const urls = [
    "/assets/characters/idle_front.png",
    "/assets/characters/idle_back.png",
    "/assets/characters/idle_left.png",
    "/assets/characters/idle_right.png",
    "/assets/characters/walk_front.png",
    "/assets/characters/walk_back.png",
    "/assets/characters/walk_left.png",
    "/assets/characters/walk_right.png",
    "/assets/actions/bubble_blank.png",
    "/assets/actions/bubble_exclamation.png",
    "/assets/actions/bubble_question.png",
    officeLayout.office.background,
    ...Object.values(officeLayout.chairs).map((chair) => chair.path),
  ];
  const textureEntries = Object.fromEntries(
    await Promise.all(urls.map(async (url) => [url, await PIXI.Assets.load(url)])),
  );

  for (const key of [
    "idle_front",
    "idle_back",
    "idle_left",
    "idle_right",
    "walk_front",
    "walk_back",
    "walk_left",
    "walk_right",
  ]) {
    CHARACTER_TEXTURES[key] = textureEntries[`/assets/characters/${key}.png`];
  }

  ACTION_BUBBLES.blank = textureEntries["/assets/actions/bubble_blank.png"];
  ACTION_BUBBLES.exclamation = textureEntries["/assets/actions/bubble_exclamation.png"];
  ACTION_BUBBLES.question = textureEntries["/assets/actions/bubble_question.png"];

  return textureEntries;
}

async function buildScene() {
  const { layout } = await fetch(API.state).then((response) => response.json());
  officeLayout = layout;
  const assets = await loadTextures();

  app = new PIXI.Application();
  await app.init({
    antialias: true,
    autoDensity: true,
    backgroundAlpha: 0,
    resizeTo: stateElements.host,
  });
  stateElements.host.appendChild(app.canvas);

  sceneRoot = new PIXI.Container();
  chairLayer = new PIXI.Container();
  characterLayer = new PIXI.Container();
  debugLayer = new PIXI.Container();
  debugGraphics = new PIXI.Graphics();
  characterLayer.sortableChildren = true;
  app.stage.addChild(sceneRoot);

  const background = new PIXI.Sprite(assets[officeLayout.office.background]);
  background.width = officeLayout.office.width;
  background.height = officeLayout.office.height;

  debugLayer.addChild(debugGraphics);
  sceneRoot.addChild(background, chairLayer, characterLayer, debugLayer);

  officeLayout.desks.forEach((desk) => {
    const texture = assets[officeLayout.chairs[desk.chair_type].path];
    const chair = new PIXI.Sprite(texture);
    chair.anchor.set(0.5);
    chair.x = desk.chair_x;
    chair.y = desk.chair_y;
    chair.width = desk.chair_width;
    chair.height = desk.chair_height;
    chairLayer.addChild(chair);
  });

  fitScene();
  window.addEventListener("resize", fitScene);
  app.ticker.add(() => {
    for (const view of characterViews.values()) {
      view.tick(app.ticker.deltaMS);
    }
    sortCharacterLayer();
    renderDebug();
  });
}

function renderDebug() {
  debugLayer.visible = debugEnabled;
  if (!debugEnabled || !officeLayout) {
    return;
  }

  const g = debugGraphics;
  g.clear();
  for (const area of officeLayout.walk_areas) {
    g.rect(area.x, area.y, area.width, area.height).fill({ color: 0x3f7d57, alpha: 0.12 });
    g.rect(area.x, area.y, area.width, area.height).stroke({ color: 0x3f7d57, width: 1, alpha: 0.8 });
  }

  for (const desk of officeLayout.desks) {
    g.rect(desk.desk_zone.x, desk.desk_zone.y, desk.desk_zone.width, desk.desk_zone.height).stroke({
      color: 0xd46a3e,
      width: 1.5,
      alpha: 0.9,
    });
    g.circle(desk.sit_x, desk.sit_y, 4).fill(0xd46a3e);
    g.circle(desk.approach_x, desk.approach_y, 4).fill(0x265073);
  }

  g.circle(officeLayout.whiteboard_target.x, officeLayout.whiteboard_target.y, 6).fill(0x173b54);
}

function syncSelectedCharacter(characters) {
  if (!selectedCharacterId || !characters.some((character) => character.id === selectedCharacterId)) {
    selectedCharacterId = characters[0]?.id || "";
  }
}

function syncCharacters(characters) {
  const seen = new Set();
  characters.forEach((character) => {
    seen.add(character.id);
    let view = characterViews.get(character.id);
    if (!view) {
      view = new CharacterView(character);
      characterViews.set(character.id, view);
      characterLayer.addChild(view);
    }
    view.applyState(character);
  });

  for (const [characterId, view] of characterViews.entries()) {
    if (!seen.has(characterId)) {
      characterLayer.removeChild(view);
      view.destroy();
      characterViews.delete(characterId);
    }
  }
}

async function refreshState() {
  const snapshot = await fetch(API.state).then((response) => response.json());
  syncCharacters(snapshot.characters);
  syncSelectedCharacter(snapshot.characters);
  return snapshot;
}

function nextDemoWorkerId() {
  let count = characterViews.size + 1;
  let characterId = `worker-${String(count).padStart(2, "0")}`;
  while (characterViews.has(characterId)) {
    count += 1;
    characterId = `worker-${String(count).padStart(2, "0")}`;
  }
  return { count, characterId };
}

async function spawnDemoWorker() {
  const { count, characterId } = nextDemoWorkerId();
  const deskId = officeLayout.desks[(count - 1) % officeLayout.desks.length].id;
  const character = await postJson(API.spawn, {
    character_id: characterId,
    name: `Worker ${count}`,
    desk_id: deskId,
  });
  selectedCharacterId = character.id;
  await refreshState();
}

async function seedDemoScene() {
  const snapshot = await refreshState();
  if (snapshot.characters.length) {
    return;
  }

  await spawnDemoWorker();
  await spawnDemoWorker();
  await spawnDemoWorker();

  const [firstDesk] = officeLayout.desks;
  await postJson("/api/characters/worker-01/sit", { desk_id: firstDesk.id });
  await postJson("/api/characters/worker-02/go-whiteboard");
  await postJson("/api/characters/worker-03/loiter");
  await refreshState();
}

async function init() {
  await buildScene();
  if (demoMode) {
    await seedDemoScene();
  } else {
    await refreshState();
  }
  window.setInterval(() => {
    refreshState().catch((error) => console.error(error));
  }, 300);
}

init().catch((error) => console.error(error));
