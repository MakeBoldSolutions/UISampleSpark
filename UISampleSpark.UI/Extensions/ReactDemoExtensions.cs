using UISampleSpark.UI.Integrations;
using UISampleSpark.UI.Themes;
using WebSpark.Bootswatch;

namespace UISampleSpark.UI.Extensions;

/// <summary>Registers the React demo, its themes and their server-owned integrations.</summary>
public static class ReactDemoExtensions
{
    /// <summary>Adds the themes and the named, bounded third-party client. Browser headers and cookies are never forwarded.</summary>
    public static IServiceCollection AddReactDemoServices(this IServiceCollection services)
    {
        services.AddBootswatchBundledThemes();
        services.AddSingleton<SpkThemeCatalog>();
        services.AddMemoryCache();
        services.AddHttpClient<IJokeClient, JokeClient>(client =>
        {
            client.BaseAddress = new Uri("https://v2.jokeapi.dev/");
            client.Timeout = TimeSpan.FromSeconds(8);
            client.MaxResponseContentBufferSize = 64 * 1024;
            client.DefaultRequestHeaders.Accept.ParseAdd("application/json");
            client.DefaultRequestHeaders.UserAgent.ParseAdd("UISampleSpark/1.0");
        }).ConfigurePrimaryHttpMessageHandler(() => new HttpClientHandler
        {
            AllowAutoRedirect = false,
            UseCookies = false
        });
        return services;
    }

    /// <summary>Serves the React app, and redirects the addresses of the two apps it replaced.</summary>
    public static IEndpointRouteBuilder MapReactDemos(this IEndpointRouteBuilder app)
    {
        app.MapMethods("/react", [HttpMethods.Get, HttpMethods.Head], SpkThemeDocument.ServeAsync).ExcludeFromDescription();
        app.MapGet("/react/bootstrap/{*path:nonfile}", () => Results.Redirect($"/react/?theme={SpkThemeCatalog.BootstrapDefault}", permanent: true)).ExcludeFromDescription();
        app.MapGet("/react/tailwind/{*path:nonfile}", () => Results.Redirect($"/react/?theme={SpkThemeCatalog.TailwindDefault}", permanent: true)).ExcludeFromDescription();
        return app;
    }
}
