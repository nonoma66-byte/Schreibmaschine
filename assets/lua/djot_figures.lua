-- SchreibmaschinePY Pandoc Lua-Filter: Bildunterschriften, Ausrichtung, Rahmen, Quellen & Tabellen-Fallback
local function split_caption_breaks(inlines)
  local out = pandoc.List()
  for _, inl in ipairs(inlines) do
    if inl.t == "Str" and inl.text:find("\\", 1, true) then
      local pos = 1
      local len = #inl.text
      while pos <= len do
        local s = inl.text:find("\\", pos, true)
        if s then
          local chunk = inl.text:sub(pos, s - 1)
          if chunk ~= "" then
            out:insert(pandoc.Str(chunk))
          end
          out:insert(pandoc.LineBreak())
          pos = s + 1
        else
          local chunk = inl.text:sub(pos)
          if chunk ~= "" then
            out:insert(pandoc.Str(chunk))
          end
          break
        end
      end
    elseif inl.t == "Emph" or inl.t == "Strong" or inl.t == "SmallCaps"
        or inl.t == "Strikeout" or inl.t == "Superscript" or inl.t == "Subscript"
        or inl.t == "Span" or inl.t == "Quoted" or inl.t == "Link" then
      inl.content = split_caption_breaks(inl.content)
      out:insert(inl)
    else
      out:insert(inl)
    end
  end
  return out
end

local function parse_quelle_inlines(raw)
  local fmt = raw:find("%[[^%]]*@[A-Za-z0-9_:-]+") and "markdown+citations" or "djot"
  local doc = pandoc.read(raw, fmt)
  if doc and #doc.blocks > 0 then
    local blk = doc.blocks[1]
    if blk.t == "Para" or blk.t == "Plain" then
      return split_caption_breaks(blk.content)
    end
  end
  return split_caption_breaks(pandoc.List({ pandoc.Str(raw) }))
end

function Para(el)
  local img = nil
  local trailing = pandoc.List()

  for i, inl in ipairs(el.content) do
    if i == 1 and inl.t == "Image" then
      img = inl
    elseif img ~= nil and (inl.t == "Cite" or inl.t == "Note" or inl.t == "Space" or inl.t == "SoftBreak") then
      trailing:insert(inl)
    else
      return nil
    end
  end

  if not img then
    return nil
  end

  local align = nil
  local no_frame = false
  local kept_classes = pandoc.List()
  for _, cls in ipairs(img.classes) do
    if cls == "zentriert" or cls == "center" then
      align = "center"
    elseif cls == "links" or cls == "left" then
      align = "left"
    elseif cls == "rechts" or cls == "right" then
      align = "right"
    elseif cls == "ohne-rahmen" or cls == "no-frame" then
      no_frame = true
    else
      kept_classes:insert(cls)
    end
  end

  local rahmen_attr = img.attributes["rahmen"]
  if rahmen_attr then
    if rahmen_attr:lower():match("^%s*false%s*$") then
      no_frame = true
    end
    img.attributes["rahmen"] = nil
  end

  for _, dim_key in ipairs({ "width", "height" }) do
    local dv = img.attributes[dim_key]
    if dv then
      img.attributes[dim_key] = dv:gsub("(%d),(%d)", "%1.%2"):gsub("^%s+", ""):gsub("%s+$", "")
    end
  end

  local quelle_raw = img.attributes["quelle"]
  if quelle_raw then
    quelle_raw = quelle_raw:match("^%s*(.-)%s*$")
    img.attributes["quelle"] = nil
  end

  local cap_inlines = split_caption_breaks(img.caption)

  local has_trailing_cite = false
  for _, inl in ipairs(trailing) do
    if inl.t == "Cite" or inl.t == "Note" then
      has_trailing_cite = true
      break
    end
  end

  if has_trailing_cite then
    if #cap_inlines > 0 and trailing[1].t ~= "Space" then
      cap_inlines:insert(pandoc.Space())
    end
    for _, inl in ipairs(trailing) do
      cap_inlines:insert(inl)
    end
  end

  if quelle_raw and quelle_raw ~= "" then
    local q_inlines = parse_quelle_inlines(quelle_raw)
    if #cap_inlines > 0 then
      cap_inlines:insert(pandoc.LineBreak())
    end
    if FORMAT == "typst" then
      cap_inlines:insert(pandoc.RawInline("typst", '#text(size: 0.88em, style: "normal")['))
      for _, qi in ipairs(q_inlines) do
        cap_inlines:insert(qi)
      end
      cap_inlines:insert(pandoc.RawInline("typst", "]"))
    else
      cap_inlines:insert(pandoc.Span(q_inlines, pandoc.Attr("", { "bild-quelle" }, {})))
    end
  end

  if #cap_inlines == 0 and align == nil and not no_frame then
    return nil
  end

  local fig_attr = pandoc.Attr(img.identifier, img.classes, {})
  img.identifier = ""
  img.classes = kept_classes

  local caption = #cap_inlines > 0
    and pandoc.Caption({ pandoc.Plain(cap_inlines) })
    or pandoc.Caption({})

  local fig = pandoc.Figure({ pandoc.Plain({ img }) }, caption, fig_attr)

  if FORMAT == "typst" then
    local blocks = pandoc.List()
    if no_frame then
      blocks:insert(pandoc.RawBlock("typst", '#state("sm-no-frame", false).update(true)'))
    end
    if align ~= nil then
      blocks:insert(pandoc.RawBlock("typst", "#align(" .. align .. ")["))
      blocks:insert(fig)
      blocks:insert(pandoc.RawBlock("typst", "]"))
    else
      blocks:insert(fig)
    end
    if no_frame then
      blocks:insert(pandoc.RawBlock("typst", '#state("sm-no-frame", false).update(false)'))
    end
    if #blocks == 1 then
      return blocks[1]
    end
    return blocks
  end

  return fig
end

function RawBlock(el)
  if el.format == "html" and (
    el.text:find("<!-- sm-table-fallback -->", 1, true)
    or el.text:find("<!-- sm-typst-html -->", 1, true)
  ) then
    if FORMAT == "html" or FORMAT == "html5" or FORMAT == "epub" or FORMAT == "epub3" then
      return el
    end
    local doc = pandoc.read(el.text, "html")
    if doc and #doc.blocks > 0 then
      return doc.blocks
    end
  end
  return nil
end
