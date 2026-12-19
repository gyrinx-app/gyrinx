import { Button, Card, SplitRow, Table, Text } from "../../../ui";

export default function Example() {
    return (
        <Card
            flush
            header={
                <SplitRow>
                    <div>
                        <Text as="div" variant="strong">
                            Roster
                        </Text>
                        <Text as="div" variant="supporting">
                            3 fighters
                        </Text>
                    </div>
                    <Button size="sm" variant="primary">
                        Recruit
                    </Button>
                </SplitRow>
            }
        >
            <Table>
                <thead>
                    <tr>
                        <th>Name</th>
                        <th>Class</th>
                        <th>Cost</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td>Kaine</td>
                        <td>Leader</td>
                        <td>145</td>
                    </tr>
                    <tr>
                        <td>Vex</td>
                        <td>Champion</td>
                        <td>110</td>
                    </tr>
                    <tr>
                        <td>Scrap</td>
                        <td>Juve</td>
                        <td>40</td>
                    </tr>
                </tbody>
            </Table>
        </Card>
    );
}
