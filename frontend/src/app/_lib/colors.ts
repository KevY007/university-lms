import type { ColorButtonKey } from "../_interfaces";

/*
 * UniLMS colour roles (see DESIGN.md). Tailwind's colour families are remapped in
 * css/_palette.css, so: blue = accent (bottle green), red = brick, green = moss,
 * yellow = ochre, gray/slate = paper and umber ink.
 */

export const colorsBgLight = {
  white: "bg-white text-ink",
  light: "bg-white text-ink",
  contrast: "bg-ink text-white",
  success: "bg-green-600 border-green-600 text-white",
  danger: "bg-red-600 border-red-600 text-white",
  warning: "bg-yellow-600 border-yellow-600 text-white",
  info: "bg-blue-600 border-blue-600 text-white",
};

export const colorsText = {
  white: "text-ink",
  light: "text-gray-700",
  contrast: "text-ink",
  success: "text-green-700",
  danger: "text-red-700",
  warning: "text-yellow-700",
  info: "text-blue-700",
};

export const colorsOutline = {
  white: [colorsText.white, "border-gray-300"].join(" "),
  light: [colorsText.light, "border-gray-300"].join(" "),
  contrast: [colorsText.contrast, "border-ink"].join(" "),
  success: [colorsText.success, "border-green-600"].join(" "),
  danger: [colorsText.danger, "border-red-600"].join(" "),
  warning: [colorsText.warning, "border-yellow-600"].join(" "),
  info: [colorsText.info, "border-blue-600"].join(" "),
};

export const getButtonColor = (
  color: ColorButtonKey,
  isOutlined: boolean,
  hasHover: boolean,
  isActive = false,
) => {
  if (color === "void") {
    return "";
  }

  const colors = {
    active: {
      white: "bg-gray-200",
      whiteDark: "bg-gray-200",
      lightDark: "bg-gray-200",
      contrast: "bg-gray-700",
      success: "bg-green-800",
      danger: "bg-red-800",
      warning: "bg-yellow-800",
      info: "bg-blue-800",
    },
    bg: {
      white: "bg-white text-ink",
      whiteDark: "bg-white text-ink",
      lightDark: "bg-gray-100 text-ink",
      contrast: "bg-ink text-white",
      success: "bg-green-600 text-white",
      danger: "bg-red-600 text-white",
      warning: "bg-yellow-600 text-white",
      info: "bg-blue-600 text-white",
    },
    bgHover: {
      white: "hover:bg-gray-100",
      whiteDark: "hover:bg-gray-100",
      lightDark: "hover:bg-gray-200",
      contrast: "hover:bg-gray-700",
      success: "hover:bg-green-700 hover:border-green-700",
      danger: "hover:bg-red-700 hover:border-red-700",
      warning: "hover:bg-yellow-700 hover:border-yellow-700",
      info: "hover:bg-blue-700 hover:border-blue-700",
    },
    borders: {
      white: "border-gray-300",
      whiteDark: "border-gray-300",
      lightDark: "border-gray-200",
      contrast: "border-ink",
      success: "border-green-600",
      danger: "border-red-600",
      warning: "border-yellow-600",
      info: "border-blue-600",
    },
    text: {
      contrast: "text-ink",
      success: "text-green-700",
      danger: "text-red-700",
      warning: "text-yellow-700",
      info: "text-blue-700",
    },
    outlineHover: {
      contrast: "hover:bg-ink hover:text-white",
      success: "hover:bg-green-600 hover:text-white",
      danger: "hover:bg-red-600 hover:text-white",
      warning: "hover:bg-yellow-600 hover:text-white",
      info: "hover:bg-blue-600 hover:text-white",
    },
  };

  const isOutlinedProcessed = isOutlined && ["white", "whiteDark", "lightDark"].indexOf(color) < 0;

  const base = [colors.borders[color]];

  if (isActive) {
    base.push(colors.active[color]);
  } else {
    base.push(isOutlinedProcessed ? colors.text[color] : colors.bg[color]);
  }

  if (hasHover) {
    base.push(isOutlinedProcessed ? colors.outlineHover[color] : colors.bgHover[color]);
  }

  return base.join(" ");
};
