-- SchreibmaschinePY Pandoc Lua-Filter: Office/HTML-Import bereinigen (Div-, Span- & Attribut-Ballast entfernen)
function Div(el)
  local blocks = pandoc.List()
  for _, blk in ipairs(el.content) do
    if blk.t == "Plain" then
      blocks:insert(pandoc.Para(blk.content))
    else
      blocks:insert(blk)
    end
  end
  return blocks
end

function Span(el)
  return el.content
end

local function strip_attr(el)
  el.attr = pandoc.Attr()
  return el
end

Header = strip_attr
Link = strip_attr
Image = strip_attr
Table = strip_attr
Code = strip_attr

function CodeBlock(el)
  el.identifier = ""
  el.attributes = {}
  return el
end

function RawBlock(el)
  if el.format == "html" then
    return {}
  end
end

function RawInline(el)
  if el.format == "html" then
    return {}
  end
end
