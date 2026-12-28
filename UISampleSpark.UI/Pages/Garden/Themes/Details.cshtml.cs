using Microsoft.AspNetCore.Mvc.RazorPages;
using UISampleSpark.UI.Themes;

namespace UISampleSpark.UI.Pages.Garden.Themes;

/// <summary>How one theme was built.</summary>
/// <param name="catalog">The themes on offer.</param>
/// <param name="environment">Finds the stylesheet, to show its size.</param>
public class DetailsModel(SpkThemeCatalog catalog, IWebHostEnvironment environment) : PageModel
{
    /// <summary>The theme, or null when there is no theme with that name.</summary>
    public SpkTheme? Theme { get; private set; }

    /// <summary>The stylesheet's size in KB before compression, or null when the file is missing.</summary>
    public long? SizeInKb { get; private set; }

    /// <summary>Shows the theme, or a 404 page.</summary>
    /// <param name="name">The theme's id, such as <c>sketchy</c>. Only names in the catalog are used in a path.</param>
    public void OnGet(string name)
    {
        Theme = catalog.Find(name);
        if (Theme is null)
        {
            Response.StatusCode = StatusCodes.Status404NotFound;
            return;
        }

        var file = environment.WebRootFileProvider.GetFileInfo(Theme.Href.Split('?')[0]);
        SizeInKb = file.Exists ? (file.Length + 512) / 1024 : null;
    }
}
