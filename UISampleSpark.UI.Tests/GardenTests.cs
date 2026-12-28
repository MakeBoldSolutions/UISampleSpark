using System.Text.RegularExpressions;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.DependencyInjection;
using UISampleSpark.Core.Interfaces;
using UISampleSpark.Core.Models;

namespace UISampleSpark.UI.Tests;

/// <summary>The garden's server-rendered pages. This client runs no scripts, so it also shows that none are needed.</summary>
[TestClass]
[DoNotParallelize]
public sealed class GardenTests
{
    private static WebApplicationFactory<Program>? _factory;

    [ClassInitialize]
    public static void Initialize(TestContext _) => _factory = new WebApplicationFactory<Program>();

    [ClassCleanup]
    public static void Cleanup() => _factory?.Dispose();

    [TestMethod]
    public async Task Employee_CanBeCreatedChangedAndDeleted()
    {
        using HttpClient client = _factory!.CreateClient();

        string created = await PostAsync(client, "/Garden/Employees/Create", Fields("  Garden <Tester>  ")).ConfigureAwait(false);
        StringAssert.Contains(created, "Employee created.");
        StringAssert.Contains(created, "Garden &lt;Tester&gt;</h1>");
        string id = Regex.Match(created, @"Employees/Edit/(\d+)").Groups[1].Value;

        var changes = Fields("Garden Editor");
        changes["Form.Age"] = "41";
        string updated = await PostAsync(client, $"/Garden/Employees/Edit/{id}", changes).ConfigureAwait(false);
        StringAssert.Contains(updated, "Employee updated.");
        StringAssert.Contains(updated, "<strong>41</strong>");

        string deleted = await PostAsync(client, $"/Garden/Employees/Delete/{id}", []).ConfigureAwait(false);
        StringAssert.Contains(deleted, "Employee deleted.");
        using HttpResponseMessage missing = await client.GetAsync($"/Garden/Employees/Details/{id}").ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.NotFound, missing.StatusCode);
        StringAssert.Contains(await missing.Content.ReadAsStringAsync().ConfigureAwait(false), "This employee does not exist.");
    }

    [TestMethod]
    [DataRow("Name", "   ", "Name is required.")]
    [DataRow("Age", "17", "Employees must be at least 18.")]
    [DataRow("Age", "", "Age is required.")]
    [DataRow("State", "", "State is required.")]
    [DataRow("Country", "", "Country is required.")]
    [DataRow("Department", "", "Choose a department.")]
    [DataRow("Department", "999", "Choose a department.")]
    [DataRow("Gender", "9", "The value &#x27;9&#x27; is invalid.")]
    [DataRow("Age", "abc", "The value &#x27;abc&#x27; is not valid for Age.")]
    public async Task InvalidField_ShowsItsErrorAndSavesNothing(string field, string value, string error)
    {
        using HttpClient client = _factory!.CreateClient();
        int before = await CountAsync().ConfigureAwait(false);
        var fields = Fields("Invalid Person");
        fields[$"Form.{field}"] = value;

        string html = await PostAsync(client, "/Garden/Employees/Create", fields).ConfigureAwait(false);

        StringAssert.Contains(html, $"<p id=\"{field}-error\" class=\"spk-error\">{error}</p>");
        Assert.HasCount(1, Regex.Matches(html, "aria-invalid=\"true\""));
        Assert.HasCount(1, Regex.Matches(html, " autofocus"));
        if (field != "Name") StringAssert.Contains(html, "value=\"Invalid Person\"");
        Assert.AreEqual(before, await CountAsync().ConfigureAwait(false));
    }

    [TestMethod]
    public async Task EditingAnEmployeeThatWasDeleted_Returns404AndDoesNotCreateOne()
    {
        using HttpClient client = _factory!.CreateClient();
        using IServiceScope scope = _factory.Services.CreateScope();
        var service = scope.ServiceProvider.GetRequiredService<IEmployeeService>();
        EmployeeDto saved = (await service.SaveAsync(new EmployeeDto(0, "Soon Gone", 30, "TX", "USA", EmployeeDepartmentEnum.IT), default).ConfigureAwait(false)).Resource!;
        string token = Token(await client.GetStringAsync($"/Garden/Employees/Edit/{saved.Id}").ConfigureAwait(false));
        await service.DeleteAsync(saved.Id, default).ConfigureAwait(false);
        int before = await CountAsync().ConfigureAwait(false);

        foreach (string page in new[] { "Edit", "Delete" })
        {
            var fields = Fields("Back Again");
            fields["__RequestVerificationToken"] = token;
            using var content = new FormUrlEncodedContent(fields);
            using HttpResponseMessage response = await client.PostAsync($"/Garden/Employees/{page}/{saved.Id}", content).ConfigureAwait(false);
            Assert.AreEqual(HttpStatusCode.NotFound, response.StatusCode, page);
        }

        Assert.AreEqual(before, await CountAsync().ConfigureAwait(false));
    }

    [TestMethod]
    public async Task DepartmentAddedLater_CanBeChosen()
    {
        using HttpClient client = _factory!.CreateClient();
        using IServiceScope scope = _factory.Services.CreateScope();
        string name = $"Research {Guid.NewGuid():N}";
        int id = (await scope.ServiceProvider.GetRequiredService<IDepartmentService>().SaveAsync(null, name, "", default).ConfigureAwait(false)).Resource!.Id;
        var fields = Fields("New Department Person");
        fields["Form.Department"] = $"{id}";

        string html = await PostAsync(client, "/Garden/Employees/Create", fields).ConfigureAwait(false);

        StringAssert.Contains(html, $"<span class=\"spk-badge\">{name}</span>");
    }

    [TestMethod]
    public async Task PageNumberOutOfRange_ShowsTheNearestPage()
    {
        using HttpClient client = _factory!.CreateClient();
        int total = await CountAsync().ConfigureAwait(false);
        int last = (total + 9) / 10;

        StringAssert.Contains(await client.GetStringAsync("/Garden/Employees?pageNumber=-5").ConfigureAwait(false), $"{total} employees · Page 1 of {last}");
        StringAssert.Contains(await client.GetStringAsync("/Garden/Employees?pageNumber=9999").ConfigureAwait(false), $"{total} employees · Page {last} of {last}");
    }

    [TestMethod]
    public async Task ThemeFromTheAddress_IsRememberedOnGardenAndReactPages()
    {
        using HttpClient client = _factory!.CreateClient();

        StringAssert.Contains(await client.GetStringAsync("/Garden?theme=sketchy").ConfigureAwait(false), "data-theme=\"sketchy\"");
        StringAssert.Contains(await client.GetStringAsync("/Garden/Employees").ConfigureAwait(false), "data-theme=\"sketchy\"");
        StringAssert.Contains(await client.GetStringAsync("/react/").ConfigureAwait(false), "data-theme=\"sketchy\"");
        StringAssert.Contains(await client.GetStringAsync("/Garden/Employees?theme=nope").ConfigureAwait(false), "data-theme=\"sketchy\"");
    }

    [TestMethod]
    [DataRow("Create")]
    [DataRow("Edit/1")]
    [DataRow("Delete/1")]
    public async Task PostWithoutAToken_IsRejected(string page)
    {
        using HttpClient client = _factory!.CreateClient();
        using var content = new FormUrlEncodedContent(Fields("No Token"));
        using HttpResponseMessage response = await client.PostAsync($"/Garden/Employees/{page}", content).ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.BadRequest, response.StatusCode);
    }

    private static Dictionary<string, string> Fields(string name) => new()
    {
        ["Form.Name"] = name, ["Form.Age"] = "30", ["Form.State"] = "TX", ["Form.Country"] = "USA",
        ["Form.Department"] = "2", ["Form.Gender"] = "Other",
    };

    private static string Token(string html)
    {
        MatchCollection tokens = Regex.Matches(html, "name=\"__RequestVerificationToken\" type=\"hidden\" value=\"([^\"]+)\"");
        Assert.HasCount(1, tokens);
        return tokens[0].Groups[1].Value;
    }

    private static async Task<string> PostAsync(HttpClient client, string address, Dictionary<string, string> fields)
    {
        fields["__RequestVerificationToken"] = Token(await client.GetStringAsync(address).ConfigureAwait(false));
        using var content = new FormUrlEncodedContent(fields);
        using HttpResponseMessage response = await client.PostAsync(address, content).ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.OK, response.StatusCode);
        return await response.Content.ReadAsStringAsync().ConfigureAwait(false);
    }

    private static async Task<int> CountAsync()
    {
        using IServiceScope scope = _factory!.Services.CreateScope();
        return await scope.ServiceProvider.GetRequiredService<IEmployeeService>().CountEmployeesAsync(default).ConfigureAwait(false);
    }
}
