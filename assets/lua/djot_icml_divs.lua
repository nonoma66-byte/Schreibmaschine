-- SchreibmaschinePY Pandoc Lua-Filter: Benannte Djot-Divs als InDesign-ICML-Absatzformate
local function sanitize_style_name(name)
  return (name or ""):gsub('[<>&"\']', "")
end

function Div(el)
  if FORMAT ~= "icml" then
    return nil
  end
  if el.identifier == "refs" or not el.classes or #el.classes == 0 then
    return nil
  end

  local style_name = sanitize_style_name(el.classes[1])
  if style_name == "" then
    return nil
  end

  local fragment = pandoc.write(pandoc.Pandoc(el.content), "icml")
  if not fragment or fragment == "" then
    return nil
  end

  local target = 'AppliedParagraphStyle="ParagraphStyle/' .. style_name .. '"'
  local replaced, count = fragment:gsub('AppliedParagraphStyle="ParagraphStyle/Paragraph"', target)
  if count == 0 then
    replaced = fragment:gsub('AppliedParagraphStyle="ParagraphStyle/[^"]+"', target)
  end

  return pandoc.RawBlock("icml", replaced)
end
