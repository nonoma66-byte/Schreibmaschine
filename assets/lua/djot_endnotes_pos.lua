-- SchreibmaschinePY Pandoc Lua-Filter: Endnoten-Anker vor dem Literaturverzeichnis (Typst)
function Pandoc(doc)
  if FORMAT ~= "typst" then
    return nil
  end
  local blocks = doc.blocks
  local lang = pandoc.utils.stringify(doc.meta.lang or "de")
  local bib_title = lang:sub(1, 2) == "en" and "References" or "Literaturverzeichnis"

  for i = 1, #blocks do
    local blk = blocks[i]
    if blk.t == "Div" and blk.identifier == "refs" then
      local has_heading = (i > 1 and blocks[i - 1].t == "Header" and blocks[i - 1].level <= 2)
      if has_heading then
        table.insert(blocks, i - 1, pandoc.RawBlock("typst", '#metadata("ENDNOTES_HERE")'))
      else
        table.insert(blocks, i, pandoc.Header(1, { pandoc.Str(bib_title) }))
        table.insert(blocks, i, pandoc.RawBlock("typst", '#metadata("ENDNOTES_HERE")'))
      end
      return doc
    end
  end
  return nil
end
