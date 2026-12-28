using Microsoft.AspNetCore.Mvc.RazorPages;
using UISampleSpark.Core.Interfaces;

namespace UISampleSpark.UI.Pages.Garden;

/// <summary>One bar of the headcount chart.</summary>
/// <param name="Id">The department's id, or null for employees whose department does not exist.</param>
/// <param name="Name">The label.</param>
/// <param name="Count">The number of employees.</param>
public sealed record Headcount(int? Id, string Name, int Count);

/// <summary>The garden's dashboard.</summary>
/// <param name="service">Reads departments and employees.</param>
public class IndexModel(IEmployeeService service) : PageModel
{
    /// <summary>The number of employees.</summary>
    public int Total { get; private set; }

    /// <summary>The number of departments.</summary>
    public int DepartmentCount { get; private set; }

    /// <summary>Employees in each department, largest first. The counts add up to <see cref="Total"/>.</summary>
    public IReadOnlyList<Headcount> Headcounts { get; private set; } = [];

    /// <summary>Loads the figures.</summary>
    /// <param name="token">Stops the work when the visitor leaves.</param>
    public async Task OnGetAsync(CancellationToken token)
    {
        List<Headcount> counts = [.. (await service.GetDepartmentsAsync(true, token))
            .Select(item => new Headcount(item.Id, item.Name, item.Employees?.Length ?? 0))
            .OrderByDescending(item => item.Count).ThenBy(item => item.Name, StringComparer.OrdinalIgnoreCase)];
        DepartmentCount = counts.Count;

        int assigned = counts.Sum(item => item.Count);
        int unassigned = Math.Max(0, await service.CountEmployeesAsync(token) - assigned);
        if (unassigned > 0)
        {
            counts.Add(new Headcount(null, "Unassigned", unassigned));
        }

        Total = assigned + unassigned;
        Headcounts = counts;
    }
}
