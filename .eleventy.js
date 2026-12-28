const { DateTime } = require("luxon");
const fs = require("fs");
const pluginRss = require("@11ty/eleventy-plugin-rss");
const pluginSyntaxHighlight = require("@11ty/eleventy-plugin-syntaxhighlight");
const pluginNavigation = require("@11ty/eleventy-navigation");
const markdownIt = require("markdown-it");
const markdownItAnchor = require("markdown-it-anchor");
const Prism = require("prismjs");
const loadPrismLanguages = require("prismjs/components/");
loadPrismLanguages(["bash", "python", "sql", "yaml", "hcl", "cypher", "ruby", "json"]);
const prismAliases = { js: "javascript", sh: "bash", shell: "bash", yml: "yaml", py: "python", terraform: "hcl" };

module.exports = function(eleventyConfig) {
  // Debug: afficher les messages de débogage pendant la construction
  console.log("📊 Démarrage de la génération du site...");

  // Plugins
  eleventyConfig.addPlugin(pluginRss);
  // Configuration améliorée du plugin Syntax Highlight
  eleventyConfig.addPlugin(pluginSyntaxHighlight, {
    alwaysWrapLineHighlights: true,
    trim: true,
    lineSeparator: "\n",
    preAttributes: {
      class: "language-*",
      tabindex: 0
    }
  });
  eleventyConfig.addPlugin(pluginNavigation);

  // Inline SVG icons, read at build time from the Font Awesome Free set kept
  // in the repository. Replaces the icon font and its stylesheet.
  const iconCache = {};
  eleventyConfig.addShortcode("icon", function(name, style, extraClass) {
    const key = `${style || "solid"}/${name}`;
    if (!iconCache[key]) {
      const svg = fs.readFileSync(`fontawesome-free-5.12.1-web/svgs/${key}.svg`, "utf8");
      iconCache[key] = svg.replace(/<!--[\s\S]*?-->/g, "").trim();
    }
    const cls = ["icon", extraClass].filter(Boolean).join(" ");
    return iconCache[key].replace("<svg ", `<svg class="${cls}" aria-hidden="true" focusable="false" `);
  });

  // Copy les fichiers statiques
  eleventyConfig.addPassthroughCopy("img");
  eleventyConfig.addPassthroughCopy("css");
  eleventyConfig.addPassthroughCopy("js/hero-graph.js");
  eleventyConfig.addPassthroughCopy("favicon.ico");
  eleventyConfig.addPassthroughCopy("CNAME");
  eleventyConfig.addPassthroughCopy("site.webmanifest");

  // Formats de date
  // Changes at every build; appended to asset URLs so browsers never
  // keep a stale stylesheet or illustration after a publication.
  eleventyConfig.addGlobalData("buildId", Date.now().toString(36));

  eleventyConfig.addFilter("readingTime", content => {
    const words = String(content || "").replace(/<(style|script|pre)[\s\S]*?<\/\1>/gi, " ").replace(/<[^>]+>/g, " ").trim().split(/\s+/).filter(Boolean).length;
    return Math.max(1, Math.round(words / 220));
  });

  eleventyConfig.addFilter("readableDate", dateObj => {
    return DateTime.fromJSDate(dateObj, {zone: 'utc'}).toFormat("dd LLL yyyy");
  });

  // Format pour le sitemap et RSS
  eleventyConfig.addFilter('htmlDateString', (dateObj) => {
    return DateTime.fromJSDate(dateObj, {zone: 'utc'}).toFormat('yyyy-LL-dd');
  });

  // Raccourcir le texte (pour les résumés)
  eleventyConfig.addFilter("truncate", function(text, length) {
    if (text) {
      return text.length > length ? text.substring(0, length) + "..." : text;
    }
    return "";
  });

  // Filtre limit pour limiter le nombre d'éléments dans une collection
  eleventyConfig.addFilter("limit", function(array, limit) {
    return array.slice(0, limit);
  });

  // Filtre date pour formater les dates, y compris 'now'
  eleventyConfig.addFilter("date", function(dateObj, format) {
    if (dateObj === 'now') {
      return DateTime.now().toFormat(format);
    }
    
    if (typeof dateObj === "string") {
      return DateTime.fromISO(dateObj).toFormat(format);
    }
    
    return DateTime.fromJSDate(dateObj).toFormat(format);
  });

  // Most used categories first, for the home page sidebar
  eleventyConfig.addFilter("topCategories", function(categories, count) {
    return Object.keys(categories)
      .map(name => ({ name, count: categories[name].length }))
      .sort((x, y) => y.count - x.count || x.name.localeCompare(y.name))
      .slice(0, count);
  });

  // Articles sharing the most categories with the current one, newest first
  eleventyConfig.addFilter("relatedPosts", function(posts, currentUrl, categories, count) {
    const own = new Set(categories || []);
    return posts
      .filter(post => post.url !== currentUrl)
      .map(post => ({ post, score: (post.data.categories || []).filter(c => own.has(c)).length }))
      .sort((x, y) => y.score - x.score || y.post.date - x.post.date)
      .slice(0, count)
      .map(entry => entry.post);
  });

  // Filtre slice pour prendre un sous-ensemble d'un tableau
  eleventyConfig.addFilter("slice", function(array, start, end) {
    return array.slice(start, end);
  });

  // Filtre pour nettoyer les extraits d'articles (enlever CSS, styles et balises)
  eleventyConfig.addFilter("cleanExcerpt", function(content) {
    if (!content) return "";
    return content
      .replace(/<style[\s\S]*?<\/style>/gi, " ")
      .replace(/<script[\s\S]*?<\/script>/gi, " ")
      .replace(/<pre[\s\S]*?<\/pre>/gi, " ")
      .replace(/<table[\s\S]*?<\/table>/gi, " ")
      .replace(/<h[1-6][\s\S]*?<\/h[1-6]>/gi, " ")
      .replace(/<[^>]*>/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  });

  // Meta description for a post without one: the opening words of the
  // article body, cut at a word boundary.
  eleventyConfig.addFilter("postDescription", function(content) {
    if (!content) return "";
    let body = content.split('class="article-content">')[1] || content;
    body = body.split(/<(?:div class="article-tags|nav class="article-navigation|aside)/)[0];
    const text = eleventyConfig.getFilter("cleanExcerpt")(body);
    if (text.length <= 155) return text;
    return text.slice(0, 155).replace(/\s+\S*$/, "").replace(/[,;:.\s]+$/, "") + "…";
  });

  // Configuration Markdown améliorée
  let markdownLibrary = markdownIt({
    html: true,
    breaks: true,
    linkify: true,
    typographer: true,
  }).use(markdownItAnchor, {
    permalink: markdownItAnchor.permalink.ariaHidden({
      placement: "after",
      class: "direct-link",
      symbol: "",
      level: [1, 2, 3, 4]
    }),
    slugify: eleventyConfig.getFilter("slugify")
  });
  
  // Only turn explicit URLs (http://, https://, mailto:) into links, so that
  // file or column names such as "main.tf" are not linked by mistake.
  markdownLibrary.linkify.set({ fuzzyLink: false, fuzzyEmail: false });

  // Configuration des blocs de code
  markdownLibrary.renderer.rules.fence = function(tokens, idx, options, env, self) {
    const token = tokens[idx];
    const info = token.info ? token.info.trim() : "";
    const langName = info ? info.split(/\s+/g)[0] : "";
    const langClass = langName ? ` language-${langName}` : "";
    
    // Build-time syntax highlighting (no client-side script)
    const grammarName = prismAliases[langName] || langName;
    const grammar = Prism.languages[grammarName];
    const html = grammar
      ? Prism.highlight(token.content, grammar, grammarName)
      : markdownLibrary.utils.escapeHtml(token.content);

    const langAttr = langName ? ` data-lang="${markdownLibrary.utils.escapeHtml(langName)}"` : "";
    return `<pre class="code-block${langClass}"${langAttr}><code class="${langClass}">${html}</code></pre>`;
  };
  
  eleventyConfig.setLibrary("md", markdownLibrary);

  // Débogage pour BrowserSync
  eleventyConfig.setBrowserSyncConfig({
    callbacks: {
      ready: function(err, bs) {
        console.log('🌍 Serveur prêt!');
        console.log('⚙️ Configuration de pagination activée');
        
        // Affiche l'URL du site
        bs.addMiddleware("*", (req, res) => {
          res.writeHead(404, { "Content-Type": "text/html; charset=UTF-8" });
          res.write(`<h1>Page non trouvée</h1><p>Veuillez vérifier l'URL.</p>`);
          res.end();
        });
      }
    }
  });

  // Collections principale des articles
  eleventyConfig.addCollection("posts", function(collection) {
    const posts = collection.getFilteredByGlob("_posts/**/*.md").sort((a, b) => {
      return b.date - a.date;
    });
    // Publication dates must be spread out: two articles may never share
    // a day. Fail the build instead of publishing a batch under one date.
    const byDay = {};
    posts.forEach(post => {
      const day = DateTime.fromJSDate(post.date, { zone: "utc" }).toISODate();
      (byDay[day] = byDay[day] || []).push(post.inputPath);
    });
    const clashes = Object.entries(byDay).filter(([, files]) => files.length > 1);
    if (clashes.length) {
      throw new Error(
        "Several articles share a publication date. Give each one its own day:\n" +
        clashes.map(([day, files]) => `  ${day}: ${files.join(", ")}`).join("\n")
      );
    }
    console.log(`📚 Total number of articles: ${posts.length}`);
    return posts;
  });

  // Categories (equivalent to Jekyll categories)
  eleventyConfig.addCollection("categories", function(collection) {
    let categories = {};
    collection.getFilteredByGlob("_posts/**/*.md").forEach(function(item) {
      if ("categories" in item.data) {
        for (const category of item.data.categories) {
          if (!(category in categories)) {
            categories[category] = [];
          }
          categories[category].push(item);
        }
      }
    });
    return categories;
  });

  // Configuration de base
  return {
    dir: {
      input: ".",
      includes: "_includes",
      layouts: "_layouts",
      data: "_data",
      output: "_site"
    },
    templateFormats: [
      "md",
      "njk",
      "html",
      "liquid"
    ],
    markdownTemplateEngine: "njk",
    htmlTemplateEngine: "njk",
    dataTemplateEngine: "njk",
    passthroughFileCopy: true
  };
}; 